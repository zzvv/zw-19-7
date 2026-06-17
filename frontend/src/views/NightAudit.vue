<template>
  <div class="night-audit">
    <el-row :gutter="16">
      <el-col :span="24">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>夜审管理</span>
              <el-button type="primary" @click="loadPreCheck" :loading="preCheckLoading">
                <el-icon><Refresh /></el-icon> 刷新预检
              </el-button>
            </div>
          </template>

          <el-row :gutter="16">
            <el-col :span="8">
              <div class="stat-box warning" v-if="preCheckData && preCheckData.unsettled_count > 0">
                <div class="stat-num">{{ preCheckData.unsettled_count }}</div>
                <div class="stat-label">未结账账单</div>
              </div>
              <div class="stat-box success" v-else-if="preCheckData">
                <div class="stat-num">0</div>
                <div class="stat-label">未结账账单</div>
              </div>
            </el-col>
            <el-col :span="8">
              <div class="stat-box warning" v-if="preCheckData && preCheckData.overdue_count > 0">
                <div class="stat-num">{{ preCheckData.overdue_count }}</div>
                <div class="stat-label">应退未退房间</div>
              </div>
              <div class="stat-box success" v-else-if="preCheckData">
                <div class="stat-num">0</div>
                <div class="stat-label">应退未退房间</div>
              </div>
            </el-col>
            <el-col :span="8">
              <div class="audit-action">
                <el-button 
                  type="danger" 
                  size="large" 
                  @click="handleExecuteAudit" 
                  :loading="executing"
                  :disabled="!canExecute"
                >
                  <el-icon><Clock /></el-icon> 执行夜审
                </el-button>
                <div class="audit-tip" v-if="preCheckData && !preCheckData.can_audit">
                  <el-tag type="warning" size="small">存在未结账账单，请先处理</el-tag>
                </div>
              </div>
            </el-col>
          </el-row>

          <el-alert 
            v-for="(warning, idx) in preCheckData?.warnings || []" 
            :key="idx"
            :title="warning" 
            type="warning" 
            show-icon 
            class="mt-12"
          />
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" class="mt-16">
      <el-col :span="12">
        <el-card>
          <template #header>未结账账单</template>
          <el-table :data="preCheckData?.unsettled_accounts || []" size="small" empty-text="暂无未结账账单">
            <el-table-column prop="room_no" label="房间号" width="90" />
            <el-table-column prop="guest_name" label="客人姓名" width="100" />
            <el-table-column prop="total_charges" label="总消费" width="100">
              <template #default="{ row }">¥{{ Number(row.total_charges).toFixed(2) }}</template>
            </el-table-column>
            <el-table-column prop="total_payments" label="已支付" width="100">
              <template #default="{ row }">¥{{ Number(row.total_payments).toFixed(2) }}</template>
            </el-table-column>
            <el-table-column prop="balance" label="差额" width="100">
              <template #default="{ row }">
                <span :class="{ 'text-red': row.balance > 0 }">¥{{ Number(row.balance).toFixed(2) }}</span>
              </template>
            </el-table-column>
            <el-table-column prop="expected_checkout" label="预计离店" width="110" />
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card>
          <template #header>应退未退房间</template>
          <el-table :data="preCheckData?.overdue_rooms || []" size="small" empty-text="暂无应退未退房间">
            <el-table-column prop="room_id" label="房间ID" width="80" />
            <el-table-column prop="check_in_id" label="入住单ID" width="90" />
            <el-table-column prop="expected_checkout_date" label="预计离店" width="120" />
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag type="warning" size="small">{{ statusText(row.status) }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" class="mt-16">
      <el-col :span="24">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>夜审历史记录</span>
              <el-button type="primary" plain @click="loadAuditList" :loading="auditListLoading">
                <el-icon><Refresh /></el-icon> 刷新
              </el-button>
            </div>
          </template>
          <el-table :data="auditList" size="small">
            <el-table-column prop="audit_date" label="夜审日期" width="120" />
            <el-table-column prop="status" label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="row.status === 'completed' ? 'success' : 'warning'" size="small">
                  {{ auditStatusText(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="total_revenue" label="总营收" width="110">
              <template #default="{ row }">¥{{ Number(row.total_revenue).toFixed(2) }}</template>
            </el-table-column>
            <el-table-column prop="total_checkins" label="入住数" width="80" />
            <el-table-column prop="total_checkouts" label="退房数" width="80" />
            <el-table-column prop="occupied_rooms" label="在住房间" width="90" />
            <el-table-column prop="available_rooms" label="空闲房间" width="90" />
            <el-table-column prop="overdue_rooms" label="逾期房间" width="90" />
            <el-table-column prop="unsettled_count" label="未结账数" width="90" />
            <el-table-column prop="remark" label="备注" />
            <el-table-column prop="audit_time" label="夜审时间" width="160" />
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="16" class="mt-16">
      <el-col :span="24">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>最新营收快照</span>
              <el-date-picker 
                v-model="snapshotDate" 
                type="date" 
                placeholder="选择日期" 
                @change="loadSnapshot"
                size="small"
              />
            </div>
          </template>
          <el-row :gutter="16" v-if="snapshot">
            <el-col :span="4">
              <div class="snapshot-item">
                <div class="snapshot-label">房费收入</div>
                <div class="snapshot-value primary">¥{{ Number(snapshot.room_revenue).toFixed(2) }}</div>
              </div>
            </el-col>
            <el-col :span="4">
              <div class="snapshot-item">
                <div class="snapshot-label">餐饮收入</div>
                <div class="snapshot-value success">¥{{ Number(snapshot.food_revenue).toFixed(2) }}</div>
              </div>
            </el-col>
            <el-col :span="4">
              <div class="snapshot-item">
                <div class="snapshot-label">服务收入</div>
                <div class="snapshot-value warning">¥{{ Number(snapshot.service_revenue).toFixed(2) }}</div>
              </div>
            </el-col>
            <el-col :span="4">
              <div class="snapshot-item">
                <div class="snapshot-label">其他收入</div>
                <div class="snapshot-value info">¥{{ Number(snapshot.other_revenue).toFixed(2) }}</div>
              </div>
            </el-col>
            <el-col :span="4">
              <div class="snapshot-item">
                <div class="snapshot-label">总营收</div>
                <div class="snapshot-value danger">¥{{ Number(snapshot.total_revenue).toFixed(2) }}</div>
              </div>
            </el-col>
            <el-col :span="4">
              <div class="snapshot-item">
                <div class="snapshot-label">总收款</div>
                <div class="snapshot-value primary">¥{{ Number(snapshot.total_payments).toFixed(2) }}</div>
              </div>
            </el-col>
          </el-row>
          <el-empty v-else description="暂无营收快照数据" />
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="forceDialogVisible" title="确认强制夜审" width="400px">
      <el-alert 
        title="存在未结账账单，强制夜审可能导致账务异常" 
        type="warning" 
        show-icon 
        :closable="false"
      />
      <div class="force-dialog-content">
        <el-input 
          v-model="forceRemark" 
          type="textarea" 
          :rows="3" 
          placeholder="请输入备注（可选）"
          class="mt-12"
        />
      </div>
      <template #footer>
        <el-button @click="forceDialogVisible = false">取消</el-button>
        <el-button type="danger" @click="doExecuteAudit(true)">确认强制夜审</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Clock } from '@element-plus/icons-vue'
import { 
  getPreCheck, 
  executeAudit, 
  getAuditList, 
  getLatestSnapshot, 
  getSnapshot 
} from '../api/nightAudit.js'

const preCheckData = ref(null)
const preCheckLoading = ref(false)
const executing = ref(false)
const auditList = ref([])
const auditListLoading = ref(false)
const snapshot = ref(null)
const snapshotDate = ref(null)
const forceDialogVisible = ref(false)
const forceRemark = ref('')

const canExecute = computed(() => {
  if (!preCheckData.value) return false
  return true
})

function statusText(s) {
  const map = { pending: '待处理', resolved: '已处理' }
  return map[s] || s
}

function auditStatusText(s) {
  const map = { pending: '待执行', completed: '已完成', failed: '失败' }
  return map[s] || s
}

async function loadPreCheck() {
  preCheckLoading.value = true
  try {
    preCheckData.value = await getPreCheck()
  } catch (e) {
    if (e.response?.status === 400) {
      preCheckData.value = { can_audit: false, unsettled_count: 0, unsettled_accounts: [], overdue_count: 0, overdue_rooms: [], warnings: [e.response.data.detail] }
    }
  } finally {
    preCheckLoading.value = false
  }
}

async function loadAuditList() {
  auditListLoading.value = true
  try {
    auditList.value = await getAuditList(1, 20)
  } finally {
    auditListLoading.value = false
  }
}

async function loadSnapshot() {
  try {
    if (snapshotDate.value) {
      const d = new Date(snapshotDate.value)
      const dateStr = d.toISOString().split('T')[0]
      snapshot.value = await getSnapshot(dateStr)
    } else {
      snapshot.value = await getLatestSnapshot()
    }
  } catch (e) {
    snapshot.value = null
  }
}

function handleExecuteAudit() {
  if (!preCheckData.value) return
  
  if (!preCheckData.value.can_audit) {
    forceDialogVisible.value = true
  } else {
    doExecuteAudit(false)
  }
}

async function doExecuteAudit(force) {
  executing.value = true
  forceDialogVisible.value = false
  try {
    const result = await executeAudit(force, forceRemark.value)
    ElMessage.success(result.message || '夜审执行成功')
    forceRemark.value = ''
    await loadPreCheck()
    await loadAuditList()
    await loadSnapshot()
  } finally {
    executing.value = false
  }
}

onMounted(async () => {
  await loadPreCheck()
  await loadAuditList()
  await loadSnapshot()
})
</script>

<style scoped>
.mt-12 { margin-top: 12px; }
.mt-16 { margin-top: 16px; }

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.stat-box {
  padding: 20px;
  border-radius: 8px;
  text-align: center;
  color: #fff;
}
.stat-box.warning { background: linear-gradient(135deg, #e6a23c, #f56c6c); }
.stat-box.success { background: linear-gradient(135deg, #67c23a, #409eff); }
.stat-num { font-size: 32px; font-weight: 700; }
.stat-label { font-size: 14px; margin-top: 6px; opacity: 0.9; }

.audit-action {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  gap: 12px;
}
.audit-tip { font-size: 12px; }

.text-red { color: #f56c6c; font-weight: 600; }

.snapshot-item {
  text-align: center;
  padding: 16px;
  background: #f5f7fa;
  border-radius: 8px;
}
.snapshot-label { font-size: 13px; color: #666; }
.snapshot-value { font-size: 20px; font-weight: 700; margin-top: 6px; }
.snapshot-value.primary { color: #409eff; }
.snapshot-value.success { color: #67c23a; }
.snapshot-value.warning { color: #e6a23c; }
.snapshot-value.danger { color: #f56c6c; }
.snapshot-value.info { color: #909399; }

.force-dialog-content {
  margin-top: 16px;
}
</style>
