from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from datetime import datetime, date, timedelta
from decimal import Decimal
from app.core.database import get_db
from app.models.models import (
    NightAudit, RevenueSnapshot, OverdueRoom,
    CheckIn, Room, Charge, Payment, Reservation, Guest, User
)
from app.schemas.schemas import (
    NightAuditOut, RevenueSnapshotOut, OverdueRoomOut,
    NightAuditPreCheck, NightAuditResult, UnsettledAccount
)
from app.routers.auth import get_current_user, require_role

router = APIRouter()

def get_unsettled_accounts(db: Session, audit_date: date) -> List[UnsettledAccount]:
    unsettled = []
    today_start = datetime.combine(audit_date, datetime.min.time())
    
    all_checkins = db.query(CheckIn).all()
    
    for ci in all_checkins:
        total_charges = db.query(func.coalesce(func.sum(Charge.amount), 0)).filter(
            Charge.check_in_id == ci.id
        ).scalar() or Decimal('0')
        
        total_payments = db.query(func.coalesce(func.sum(Payment.amount), 0)).filter(
            Payment.check_in_id == ci.id
        ).scalar() or Decimal('0')
        
        balance = total_charges - total_payments
        
        if balance <= 0:
            continue
        
        expected_checkout = None
        if ci.reservation_id:
            res = db.query(Reservation).filter(Reservation.id == ci.reservation_id).first()
            if res:
                expected_checkout = res.check_out_date
        
        is_overdue = False
        if expected_checkout and expected_checkout < audit_date:
            is_overdue = True
        
        is_unsettled = False
        if ci.status == 'completed':
            if ci.check_out_time and ci.check_out_time >= today_start:
                is_unsettled = True
        elif ci.status == 'active' and is_overdue:
            is_unsettled = True
        
        if is_unsettled:
            unsettled.append(UnsettledAccount(
                check_in_id=ci.id,
                room_no=ci.room.room_no if ci.room else '',
                guest_name=ci.guest.name if ci.guest else '',
                total_charges=total_charges,
                total_payments=total_payments,
                balance=balance,
                check_in_time=ci.check_in_time,
                expected_checkout=expected_checkout
            ))
    
    return unsettled

def get_overdue_rooms(db: Session, audit_date: date) -> List[dict]:
    overdue_list = []
    active_checkins = db.query(CheckIn).filter(CheckIn.status == 'active').all()
    
    for ci in active_checkins:
        expected_checkout = None
        if ci.reservation_id:
            res = db.query(Reservation).filter(Reservation.id == ci.reservation_id).first()
            if res:
                expected_checkout = res.check_out_date
        
        if expected_checkout and expected_checkout < audit_date:
            overdue_list.append({
                'room_id': ci.room_id,
                'check_in_id': ci.id,
                'expected_checkout_date': expected_checkout,
                'room': ci.room,
                'check_in': ci
            })
    
    return overdue_list

def generate_revenue_snapshot(db: Session, snapshot_date: date) -> RevenueSnapshot:
    day_start = datetime.combine(snapshot_date, datetime.min.time())
    day_end = datetime.combine(snapshot_date, datetime.max.time())
    
    charges = db.query(Charge).filter(
        Charge.charge_time >= day_start,
        Charge.charge_time <= day_end
    ).all()
    
    room_revenue = Decimal('0')
    food_revenue = Decimal('0')
    service_revenue = Decimal('0')
    other_revenue = Decimal('0')
    
    for c in charges:
        item = c.item_name
        amount = c.amount or Decimal('0')
        if '房费' in item or '房' in item:
            room_revenue += amount
        elif '餐' in item or '饮食' in item or '餐饮' in item:
            food_revenue += amount
        elif '服务' in item or '洗衣' in item or '打扫' in item:
            service_revenue += amount
        else:
            other_revenue += amount
    
    total_charges = sum((c.amount or Decimal('0')) for c in charges)
    
    total_payments = db.query(func.coalesce(func.sum(Payment.amount), 0)).filter(
        Payment.pay_time >= day_start,
        Payment.pay_time <= day_end
    ).scalar() or Decimal('0')
    
    checkin_count = db.query(CheckIn).filter(
        CheckIn.check_in_time >= day_start,
        CheckIn.check_in_time <= day_end
    ).count()
    
    checkout_count = db.query(CheckIn).filter(
        CheckIn.check_out_time >= day_start,
        CheckIn.check_out_time <= day_end,
        CheckIn.status == 'completed'
    ).count()
    
    new_reservations = db.query(Reservation).filter(
        Reservation.created_at >= day_start,
        Reservation.created_at <= day_end
    ).count()
    
    snapshot = RevenueSnapshot(
        snapshot_date=snapshot_date,
        room_revenue=room_revenue,
        food_revenue=food_revenue,
        service_revenue=service_revenue,
        other_revenue=other_revenue,
        total_revenue=total_charges,
        total_payments=total_payments,
        total_charges=total_charges,
        checkin_count=checkin_count,
        checkout_count=checkout_count,
        new_reservations=new_reservations
    )
    
    return snapshot

@router.get("/pre-check", response_model=NightAuditPreCheck)
def pre_check(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    audit_date = date.today()
    
    existing = db.query(NightAudit).filter(NightAudit.audit_date == audit_date).first()
    if existing and existing.status == 'completed':
        raise HTTPException(status_code=400, detail="今日夜审已完成")
    
    unsettled_accounts = get_unsettled_accounts(db, audit_date)
    overdue_rooms_data = get_overdue_rooms(db, audit_date)
    
    overdue_rooms = []
    for od in overdue_rooms_data:
        overdue_rooms.append(OverdueRoomOut(
            id=0,
            room_id=od['room_id'],
            check_in_id=od['check_in_id'],
            expected_checkout_date=od['expected_checkout_date'],
            status='pending',
            created_at=datetime.now()
        ))
    
    warnings = []
    can_audit = True
    
    if unsettled_accounts:
        warnings.append(f"发现 {len(unsettled_accounts)} 个未结账账单，请先处理完成后再执行夜审")
        can_audit = False
    
    if overdue_rooms_data:
        warnings.append(f"发现 {len(overdue_rooms_data)} 个应退未退房间，请先处理完成后再执行夜审")
        can_audit = False
    
    return NightAuditPreCheck(
        can_audit=can_audit,
        unsettled_count=len(unsettled_accounts),
        unsettled_accounts=unsettled_accounts,
        overdue_count=len(overdue_rooms_data),
        overdue_rooms=overdue_rooms,
        warnings=warnings
    )

@router.post("/execute", response_model=NightAuditResult)
def execute_audit(
    remark: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager"))
):
    audit_date = date.today()
    
    existing = db.query(NightAudit).filter(NightAudit.audit_date == audit_date).first()
    if existing and existing.status == 'completed':
        raise HTTPException(status_code=400, detail="今日夜审已完成")
    
    unsettled_accounts = get_unsettled_accounts(db, audit_date)
    overdue_rooms_data = get_overdue_rooms(db, audit_date)
    
    errors = []
    if unsettled_accounts:
        errors.append(f"存在 {len(unsettled_accounts)} 个未结账账单")
    if overdue_rooms_data:
        errors.append(f"存在 {len(overdue_rooms_data)} 个应退未退房间")
    
    if errors:
        raise HTTPException(status_code=400, detail="夜审无法执行：" + "、".join(errors) + "，请先处理完成后再试")
    
    if existing:
        audit = existing
    else:
        audit = NightAudit(audit_date=audit_date)
        db.add(audit)
    
    audit.operator_id = current_user.id
    audit.audit_time = datetime.now()
    audit.status = 'completed'
    audit.remark = remark
    
    snapshot = generate_revenue_snapshot(db, audit_date)
    existing_snapshot = db.query(RevenueSnapshot).filter(
        RevenueSnapshot.snapshot_date == audit_date
    ).first()
    if existing_snapshot:
        snapshot.id = existing_snapshot.id
        db.query(RevenueSnapshot).filter(RevenueSnapshot.snapshot_date == audit_date).delete()
    db.add(snapshot)
    
    overdue_rooms_data = get_overdue_rooms(db, audit_date)
    for od in overdue_rooms_data:
        od_room = OverdueRoom(
            audit_id=audit.id,
            room_id=od['room_id'],
            check_in_id=od['check_in_id'],
            expected_checkout_date=od['expected_checkout_date'],
            status='pending',
            remark='夜审标记：应退未退'
        )
        db.add(od_room)
    
    completed_checkins = db.query(CheckIn).filter(
        CheckIn.status == 'completed',
        CheckIn.check_out_time >= datetime.combine(audit_date, datetime.min.time()),
        CheckIn.check_out_time <= datetime.combine(audit_date, datetime.max.time())
    ).all()
    
    cleaning_count = 0
    for ci in completed_checkins:
        if ci.room and ci.room.status == 'occupied':
            ci.room.status = 'cleaning'
            cleaning_count += 1
    
    total_rooms = db.query(Room).count()
    occupied = db.query(Room).filter(Room.status == 'occupied').count()
    available = db.query(Room).filter(Room.status == 'available').count()
    cleaning = db.query(Room).filter(Room.status == 'cleaning').count()
    
    audit.total_revenue = snapshot.total_revenue
    audit.total_checkins = snapshot.checkin_count
    audit.total_checkouts = snapshot.checkout_count
    audit.occupied_rooms = occupied
    audit.available_rooms = available
    audit.cleaning_rooms = cleaning
    audit.overdue_rooms = len(overdue_rooms_data)
    audit.unsettled_count = len(unsettled_accounts)
    
    db.commit()
    db.refresh(audit)
    db.refresh(snapshot)
    
    return NightAuditResult(
        success=True,
        audit=audit,
        snapshot=snapshot,
        message=f"夜审完成，共处理 {len(overdue_rooms_data)} 个逾期房间，{cleaning_count} 个房间标记为待打扫"
    )

@router.get("", response_model=List[NightAuditOut])
def list_audits(
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    query = db.query(NightAudit).order_by(NightAudit.audit_date.desc())
    total = query.count()
    audits = query.offset((page - 1) * page_size).limit(page_size).all()
    return audits

@router.get("/{audit_id}", response_model=NightAuditOut)
def get_audit(audit_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    audit = db.query(NightAudit).filter(NightAudit.id == audit_id).first()
    if not audit:
        raise HTTPException(status_code=404, detail="夜审记录不存在")
    return audit

@router.get("/{audit_id}/overdue-rooms", response_model=List[OverdueRoomOut])
def get_audit_overdue_rooms(audit_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    rooms = db.query(OverdueRoom).filter(OverdueRoom.audit_id == audit_id).all()
    return rooms

@router.get("/snapshots/latest", response_model=RevenueSnapshotOut)
def get_latest_snapshot(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    snapshot = db.query(RevenueSnapshot).order_by(RevenueSnapshot.snapshot_date.desc()).first()
    if not snapshot:
        raise HTTPException(status_code=404, detail="暂无营收快照")
    return snapshot

@router.get("/snapshots/{snapshot_date}", response_model=RevenueSnapshotOut)
def get_snapshot(snapshot_date: date, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    snapshot = db.query(RevenueSnapshot).filter(RevenueSnapshot.snapshot_date == snapshot_date).first()
    if not snapshot:
        raise HTTPException(status_code=404, detail="该日期暂无营收快照")
    return snapshot

@router.get("/overdue-rooms", response_model=List[OverdueRoomOut])
def list_overdue_rooms(
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    q = db.query(OverdueRoom).order_by(OverdueRoom.created_at.desc())
    if status:
        q = q.filter(OverdueRoom.status == status)
    return q.all()

@router.put("/overdue-rooms/{room_id}/resolve")
def resolve_overdue_room(
    room_id: int,
    remark: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin", "manager", "receptionist"))
):
    od_room = db.query(OverdueRoom).filter(OverdueRoom.id == room_id).first()
    if not od_room:
        raise HTTPException(status_code=404, detail="逾期记录不存在")
    
    od_room.status = 'resolved'
    od_room.actual_checkout_date = date.today()
    if remark:
        od_room.remark = remark
    
    db.commit()
    return {"message": "已标记为已处理"}
