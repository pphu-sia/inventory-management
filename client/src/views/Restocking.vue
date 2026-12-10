<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.subtitle') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }}</h3>
          <span class="budget-readout">{{ formatMoney(budget) }}</span>
        </div>
        <input
          v-model.number="budget"
          type="range"
          class="budget-slider"
          min="0"
          :max="maxBudget"
          :step="budgetStep"
          :disabled="maxBudget === 0"
          :aria-label="t('restocking.budget')"
        />
        <div class="slider-scale">
          <span>{{ formatMoney(0) }}</span>
          <span>{{ formatMoney(maxBudget) }}</span>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ rows.length }})</h3>
        </div>

        <div v-if="rows.length === 0" class="empty-state">{{ t('restocking.empty') }}</div>
        <template v-else>
          <div class="table-container">
            <table class="restocking-table">
              <thead>
                <tr>
                  <th class="col-check">{{ t('restocking.table.select') }}</th>
                  <th class="col-qty">{{ t('restocking.table.quantity') }}</th>
                  <th>{{ t('restocking.table.sku') }} / {{ t('restocking.table.item') }}</th>
                  <th>{{ t('restocking.table.trend') }}</th>
                  <th>{{ t('restocking.table.supplier') }}</th>
                  <th class="num">{{ t('restocking.table.unitCost') }}</th>
                  <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                  <th class="num">{{ t('restocking.table.leadTime') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in rows" :key="row.sku" :class="{ 'row-off': !row.selected }">
                  <td class="col-check">
                    <input v-model="row.selected" type="checkbox" :aria-label="row.sku" />
                  </td>
                  <td class="col-qty">
                    <input
                      v-model.number="row.quantity"
                      type="number"
                      min="1"
                      step="1"
                      :class="['qty-input', { invalid: !isValidQty(row.quantity) }]"
                    />
                  </td>
                  <td>
                    <strong>{{ row.sku }}</strong>
                    <div class="sub-text">{{ row.name }}</div>
                  </td>
                  <td>
                    <span :class="['badge', row.trend]">{{ t(`trends.${row.trend}`) }}</span>
                  </td>
                  <td>{{ row.supplier }}</td>
                  <td class="num">{{ formatMoney(row.unit_cost) }}</td>
                  <td class="num"><strong>{{ formatMoney(lineTotal(row)) }}</strong></td>
                  <td class="num">{{ row.lead_time_days }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="summary">
            <div class="summary-item">
              <span class="summary-label">{{ t('restocking.selectedTotal') }}</span>
              <span :class="['summary-value', { over: overBudget }]">{{ formatMoney(selectedTotal) }}</span>
            </div>
            <div class="summary-item">
              <span class="summary-label">{{ t('restocking.budgetLabel') }}</span>
              <span class="summary-value">{{ formatMoney(budget) }}</span>
            </div>
            <div class="summary-item">
              <span class="summary-label">{{ t('restocking.remaining') }}</span>
              <span :class="['summary-value', { over: overBudget }]">{{ formatMoney(remaining) }}</span>
            </div>
            <div class="summary-item">
              <span class="summary-label">{{ t('restocking.orderLeadTime') }}</span>
              <span class="summary-value">{{ t('orders.days', { count: orderLeadTime }) }}</span>
            </div>
          </div>
          <div v-if="overBudget" class="over-budget-note">{{ t('restocking.overBudget') }}</div>
        </template>

        <div v-if="orderError" class="error">{{ t('restocking.errorPrefix') }}{{ orderError }}</div>
        <div v-if="successOrder" class="success-message">
          <span>
            {{ t('restocking.success', { orderNumber: successOrder.order_number, days: successOrder.lead_time_days }) }}
          </span>
          <router-link to="/orders" class="success-link">{{ t('restocking.viewOrders') }}</router-link>
        </div>

        <div v-if="rows.length > 0" class="actions">
          <button type="button" class="btn-primary" :disabled="!canPlaceOrder" @click="placeOrder">
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

// Round to cents so float noise (e.g. 0.1 + 0.2) never flips the over-budget check
const round2 = (n) => Math.round(n * 100) / 100

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency } = useI18n()

    const currencySymbol = computed(() => (currentCurrency.value === 'JPY' ? '¥' : '$'))
    const formatMoney = (value) => {
      const n = Number(value)
      const safe = Number.isFinite(n) ? n : 0
      return `${currencySymbol.value}${safe.toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      })}`
    }

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])
    const budget = ref(0)
    const rows = ref([])
    const submitting = ref(false)
    const orderError = ref(null)
    const successOrder = ref(null)

    const budgetStep = 100

    // Items that are candidates for restocking: anything not trending down
    const candidates = computed(() =>
      forecasts.value.filter(f => f.trend !== 'decreasing' && Number(f.unit_cost) > 0)
    )

    // Slider max = cost of fully restocking every candidate, rounded UP to the step
    const maxBudget = computed(() => {
      const total = candidates.value.reduce(
        (sum, f) => sum + (Number(f.forecasted_demand) || 0) * Number(f.unit_cost),
        0
      )
      return Math.ceil(total / budgetStep) * budgetStep
    })

    const growth = (f) => {
      const current = Number(f.current_demand)
      const forecast = Number(f.forecasted_demand)
      if (!(current > 0)) return forecast > 0 ? Infinity : 0
      return (forecast - current) / current
    }

    // Greedy fill: increasing items first (by growth desc), then stable items.
    // Array.prototype.sort is stable, so ties keep their original order.
    const recommended = computed(() => {
      const trendRank = { increasing: 0, stable: 1 }
      const ranked = [...candidates.value].sort((a, b) => {
        const byTrend = (trendRank[a.trend] ?? 2) - (trendRank[b.trend] ?? 2)
        if (byTrend !== 0) return byTrend
        const ga = growth(a)
        const gb = growth(b)
        if (ga === gb) return 0
        return gb > ga ? 1 : -1
      })

      let remainingBudget = Number(budget.value) || 0
      const result = []
      for (const f of ranked) {
        const unit = Number(f.unit_cost)
        // Epsilon guards against float division like 0.3 / 0.1 = 2.9999999
        const qty = Math.min(
          Math.floor(Number(f.forecasted_demand)) || 0,
          Math.floor(remainingBudget / unit + 1e-9)
        )
        if (qty < 1) continue
        remainingBudget = round2(remainingBudget - qty * unit)
        result.push({
          sku: f.item_sku,
          name: f.item_name,
          trend: f.trend,
          supplier: f.supplier,
          unit_cost: unit,
          lead_time_days: f.lead_time_days,
          quantity: qty,
          selected: true
        })
      }
      return result
    })

    // Row edits (checkbox / quantity) are local state. They intentionally RESET
    // whenever the slider changes, since the recommendation is recomputed from the budget.
    watch(
      recommended,
      (list) => {
        rows.value = list
        orderError.value = null
        successOrder.value = null
      },
      { immediate: true }
    )

    const isValidQty = (q) => Number.isInteger(q) && q >= 1
    const lineTotal = (row) => (isValidQty(row.quantity) ? round2(row.quantity * row.unit_cost) : 0)

    const selectedRows = computed(() => rows.value.filter(r => r.selected))
    const selectedTotal = computed(() =>
      round2(selectedRows.value.reduce((sum, r) => sum + lineTotal(r), 0))
    )
    const remaining = computed(() => round2((Number(budget.value) || 0) - selectedTotal.value))
    const overBudget = computed(() => selectedTotal.value > round2(Number(budget.value) || 0))
    const orderLeadTime = computed(() =>
      selectedRows.value.reduce((max, r) => Math.max(max, Number(r.lead_time_days) || 0), 0)
    )

    const canPlaceOrder = computed(
      () =>
        !submitting.value &&
        selectedRows.value.length > 0 &&
        selectedRows.value.every(r => isValidQty(r.quantity)) &&
        !overBudget.value
    )

    const placeOrder = async () => {
      if (!canPlaceOrder.value) return
      submitting.value = true
      orderError.value = null
      successOrder.value = null
      try {
        const order = await api.placeRestockingOrder({
          lines: selectedRows.value.map(r => ({ sku: r.sku, quantity: r.quantity })),
          budget: Number(budget.value)
        })
        successOrder.value = order
        // Clear the selection so the same lines cannot be submitted twice
        rows.value.forEach(r => { r.selected = false })
      } catch (err) {
        orderError.value = err.response?.data?.detail || err.message
        console.error('Place order error:', err)
      } finally {
        submitting.value = false
      }
    }

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()
        // Default to roughly half of the maximum, snapped to the slider step
        budget.value = Math.round((maxBudget.value * 0.5) / budgetStep) * budgetStep
      } catch (err) {
        error.value = t('restocking.loadError') + err.message
      } finally {
        loading.value = false
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      loading,
      error,
      budget,
      maxBudget,
      budgetStep,
      rows,
      formatMoney,
      isValidQty,
      lineTotal,
      selectedTotal,
      remaining,
      overBudget,
      orderLeadTime,
      canPlaceOrder,
      submitting,
      orderError,
      successOrder,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-readout {
  font-size: 1.5rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

/* Custom range slider: slate track, blue thumb */
.budget-slider {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
  outline: none;
  cursor: pointer;
}

.budget-slider::-webkit-slider-runnable-track {
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
}

.budget-slider::-moz-range-track {
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 20px;
  height: 20px;
  margin-top: -7px;
  border-radius: 50%;
  background: #3b82f6;
  border: 3px solid #ffffff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.3);
}

.budget-slider::-moz-range-thumb {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: #3b82f6;
  border: 3px solid #ffffff;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.3);
}

.budget-slider:focus-visible::-webkit-slider-thumb {
  outline: 2px solid #3b82f6;
  outline-offset: 2px;
}

.budget-slider:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  margin-top: 0.5rem;
  font-size: 0.813rem;
  color: #64748b;
}

.restocking-table .col-check {
  width: 64px;
  text-align: center;
}

.restocking-table .col-qty {
  width: 110px;
}

.num {
  text-align: right;
}

.sub-text {
  font-size: 0.813rem;
  color: #64748b;
}

.row-off {
  opacity: 0.55;
}

.qty-input {
  width: 90px;
  padding: 0.375rem 0.5rem;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  font-size: 0.875rem;
  color: #0f172a;
}

.qty-input:focus {
  outline: 2px solid #3b82f6;
  outline-offset: 0;
}

.qty-input.invalid {
  border-color: #ef4444;
}

.summary {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 1rem;
  margin-top: 1rem;
  padding-top: 1rem;
  border-top: 1px solid #e2e8f0;
}

.summary-item {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.summary-label {
  font-size: 0.75rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.summary-value {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
}

.summary-value.over,
.over-budget-note {
  color: #ef4444;
}

.over-budget-note {
  margin-top: 0.5rem;
  font-size: 0.875rem;
  font-weight: 600;
}

.success-message {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  margin-top: 1rem;
  padding: 1rem;
  border-radius: 8px;
  border: 1px solid #a7f3d0;
  background: #ecfdf5;
  color: #065f46;
  font-size: 0.938rem;
}

.success-link {
  color: #3b82f6;
  font-weight: 600;
  text-decoration: none;
}

.success-link:hover {
  text-decoration: underline;
}

.actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 1rem;
}

.btn-primary {
  padding: 0.625rem 1.5rem;
  background: #0f172a;
  color: #ffffff;
  border: none;
  border-radius: 6px;
  font-size: 0.938rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s ease;
}

.btn-primary:hover:not(:disabled) {
  background: #1e293b;
}

.btn-primary:disabled {
  background: #cbd5e1;
  color: #64748b;
  cursor: not-allowed;
}

.empty-state {
  text-align: center;
  padding: 2rem;
  color: #64748b;
  font-size: 0.938rem;
}
</style>
