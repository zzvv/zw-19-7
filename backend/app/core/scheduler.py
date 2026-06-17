from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.core.database import SessionLocal
from app.models.models import (
    NightAudit, RevenueSnapshot, OverdueRoom,
    CheckIn, Room, Charge, Payment, Reservation
)
import logging

logging.basicConfig()
logging.getLogger('apscheduler').setLevel(logging.WARNING)

scheduler = BackgroundScheduler()

def auto_night_audit():
    db = SessionLocal()
    try:
        audit_date = date.today()
        
        existing = db.query(NightAudit).filter(
            NightAudit.audit_date == audit_date,
            NightAudit.status == 'completed'
        ).first()
        if existing:
            return
        
        today_start = datetime.combine(audit_date, datetime.min.time())
        all_checkins = db.query(CheckIn).all()
        active_checkins = db.query(CheckIn).filter(CheckIn.status == 'active').all()
        
        has_unsettled = False
        has_overdue = False
        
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
            
            if ci.status == 'completed':
                if ci.check_out_time and ci.check_out_time >= today_start:
                    has_unsettled = True
                    break
            elif ci.status == 'active' and is_overdue:
                has_unsettled = True
                break
        
        for ci in active_checkins:
            expected_checkout = None
            if ci.reservation_id:
                res = db.query(Reservation).filter(Reservation.id == ci.reservation_id).first()
                if res:
                    expected_checkout = res.check_out_date
            if expected_checkout and expected_checkout < audit_date:
                has_overdue = True
                break
        
        if has_unsettled or has_overdue:
            issues = []
            if has_unsettled:
                issues.append("未结账账单")
            if has_overdue:
                issues.append("应退未退房间")
            print(f"自动夜审跳过：存在{ '、'.join(issues) }，请人工处理后再执行")
            return
        
        unsettled_count = 0
        
        audit = NightAudit(
            audit_date=audit_date,
            status='completed',
            audit_time=datetime.now(),
            unsettled_count=unsettled_count,
            remark='自动夜审'
        )
        db.add(audit)
        db.flush()
        
        day_start = datetime.combine(audit_date, datetime.min.time())
        day_end = datetime.combine(audit_date, datetime.max.time())
        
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
            snapshot_date=audit_date,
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
        db.add(snapshot)
        
        active_checkins = db.query(CheckIn).filter(CheckIn.status == 'active').all()
        overdue_count = 0
        for ci in active_checkins:
            expected_checkout = None
            if ci.reservation_id:
                res = db.query(Reservation).filter(Reservation.id == ci.reservation_id).first()
                if res:
                    expected_checkout = res.check_out_date
            
            if expected_checkout and expected_checkout < audit_date:
                od_room = OverdueRoom(
                    audit_id=audit.id,
                    room_id=ci.room_id,
                    check_in_id=ci.id,
                    expected_checkout_date=expected_checkout,
                    status='pending',
                    remark='自动夜审标记：应退未退'
                )
                db.add(od_room)
                overdue_count += 1
        
        completed_checkins = db.query(CheckIn).filter(
            CheckIn.status == 'completed',
            CheckIn.check_out_time >= day_start,
            CheckIn.check_out_time <= day_end
        ).all()
        
        cleaning_count = 0
        for ci in completed_checkins:
            if ci.room and ci.room.status == 'occupied':
                ci.room.status = 'cleaning'
                cleaning_count += 1
        
        occupied = db.query(Room).filter(Room.status == 'occupied').count()
        available = db.query(Room).filter(Room.status == 'available').count()
        cleaning = db.query(Room).filter(Room.status == 'cleaning').count()
        
        audit.total_revenue = snapshot.total_revenue
        audit.total_checkins = snapshot.checkin_count
        audit.total_checkouts = snapshot.checkout_count
        audit.occupied_rooms = occupied
        audit.available_rooms = available
        audit.cleaning_rooms = cleaning
        audit.overdue_rooms = overdue_count
        
        db.commit()
        
    except Exception as e:
        db.rollback()
        print(f"自动夜审执行失败: {e}")
    finally:
        db.close()

def start_scheduler():
    if not scheduler.running:
        scheduler.add_job(
            auto_night_audit,
            trigger=CronTrigger(hour=0, minute=0),
            id='night_audit_daily',
            name='每日夜审',
            replace_existing=True
        )
        scheduler.start()
        print("定时任务调度器已启动，每日00:00自动执行夜审")

def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown()
        print("定时任务调度器已停止")
