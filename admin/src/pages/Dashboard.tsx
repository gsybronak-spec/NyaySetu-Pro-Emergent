import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import StatCard from '../components/StatCard'
import { adminApi } from '../lib/api'

interface MonthlyBucket {
  month: string;
  label: string;
  new_users: number;
  cases_created: number;
  documents_generated: number;
  credits_consumed: number;
  payments_count: number;
  revenue_inr: number;
  transactions_count: number;
  feedbacks_count: number;
}

interface DashboardStats {
  total_users: number;
  recent_users_30d: number;
  total_cases: number;
  total_documents_generated: number;
  total_credits_consumed: number;
  total_transactions: number;
  total_revenue_inr: number;
  paid_payments_count: number;
  total_feedbacks: number;
  open_feedbacks: number;
  replied_feedbacks: number;
  selected_month: string;
  available_months: string[];
  monthly_summary: MonthlyBucket[];
  filtered: {
    month: string;
    label: string;
    users_count: number;
    cases_count: number;
    documents_count: number;
    credits_consumed: number;
    transactions_count: number;
    payments_count: number;
    revenue_inr: number;
    feedbacks_count: number;
    open_feedbacks: number;
  };
  recent_users: Array<{
    id: string;
    name: string | null;
    mobile: string | null;
    email: string | null;
    created_at: string;
    provider: string;
  }>;
  recent_applications: Array<{
    id: string;
    user_id: string;
    user_name?: string | null;
    user_mobile?: string | null;
    template_name: string;
    language: string;
    format: string;
    created_at: string;
  }>;
  recent_payments?: Array<{
    id: string;
    user_id: string;
    user_name?: string | null;
    user_mobile?: string | null;
    plan_name?: string | null;
    amount: number;
    credits?: number;
    razorpay_payment_id?: string | null;
    created_at?: string;
  }>;
}

type DrillMetric =
  | 'users'
  | 'recent_users_30d'
  | 'payments'
  | 'documents'
  | 'cases'
  | 'credits'
  | 'transactions'
  | 'feedbacks';

const METRIC_META: Record<DrillMetric, { title: string; route?: string; routeLabel?: string }> = {
  users: { title: 'Users Directory', route: '/users', routeLabel: 'Open Users Page →' },
  recent_users_30d: { title: 'New Users (Last 30 Days)', route: '/users', routeLabel: 'Open Users Page →' },
  payments: { title: 'Payments Collected (₹)' },
  documents: { title: 'Documents Generated' },
  cases: { title: 'Cases Created', route: '/cases', routeLabel: 'Open Cases Page →' },
  credits: { title: 'Credits Consumed' },
  transactions: { title: 'All Wallet & Payment Transactions' },
  feedbacks: { title: 'User Feedback', route: '/feedback', routeLabel: 'Open Feedback Inbox →' },
};

function fmtDate(iso?: string | null) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

function fmtInr(amount?: number) {
  return `₹${Number(amount || 0).toLocaleString('en-IN')}`;
}

export default function Dashboard() {
  const navigate = useNavigate();
  const [monthFilter, setMonthFilter] = useState<string>('all');
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  // Drilldown modal state
  const drillDialogRef = useRef<HTMLDialogElement>(null);
  const [activeMetric, setActiveMetric] = useState<DrillMetric | null>(null);
  const [drillMonth, setDrillMonth] = useState<string>('all');
  const [drillQuery, setDrillQuery] = useState('');
  const [drillInput, setDrillInput] = useState('');
  const [drillPage, setDrillPage] = useState(0);
  const [drillData, setDrillData] = useState<{
    total: number;
    total_pages: number;
    total_revenue_inr?: number;
    total_credits_consumed?: number;
    items: any[];
  } | null>(null);
  const [drillLoading, setDrillLoading] = useState(false);
  const [drillErr, setDrillErr] = useState('');
  const DRILL_LIMIT = 25;

  const loadStats = useCallback((period: string) => {
    setLoading(true);
    setError('');
    adminApi.dashboardStats(period === 'all' ? undefined : period)
      .then(setStats)
      .catch((err) => setError(err.message || 'Failed to load dashboard'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadStats(monthFilter);
  }, [monthFilter, loadStats]);

  const loadDrilldown = useCallback((metric: DrillMetric, m: string, q: string, pageIdx: number) => {
    setDrillLoading(true);
    setDrillErr('');
    adminApi.dashboardDetails({
      metric,
      month: m === 'all' ? undefined : m,
      q: q || undefined,
      limit: DRILL_LIMIT,
      offset: pageIdx * DRILL_LIMIT,
    })
      .then(setDrillData)
      .catch((err) => setDrillErr(err.message || 'Failed to load details'))
      .finally(() => setDrillLoading(false));
  }, []);

  const openDrilldown = (metric: DrillMetric, customMonth?: string) => {
    const targetMonth = customMonth !== undefined
      ? customMonth
      : metric === 'recent_users_30d'
      ? '30d'
      : monthFilter;
    setActiveMetric(metric);
    setDrillMonth(targetMonth);
    setDrillQuery('');
    setDrillInput('');
    setDrillPage(0);
    setDrillData(null);

    const dlg = drillDialogRef.current;
    if (dlg && !dlg.open) {
      dlg.showModal();
    }
    loadDrilldown(metric, targetMonth, '', 0);
  };

  const closeDrilldown = () => {
    const dlg = drillDialogRef.current;
    if (dlg?.open) dlg.close();
    setActiveMetric(null);
  };

  // Fallback click-outside support where dialog closedby="any" is unavailable
  const pressedOutsideRef = useRef(false);
  const isPointerOutsideDialog = (e: React.PointerEvent<HTMLDialogElement>) => {
    const dlg = drillDialogRef.current;
    if (!dlg) return false;
    const r = dlg.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };

  const handleDrillSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeMetric) return;
    const nextQ = drillInput.trim();
    setDrillQuery(nextQ);
    setDrillPage(0);
    loadDrilldown(activeMetric, drillMonth, nextQ, 0);
  };

  const changeDrillPage = (nextPage: number) => {
    if (!activeMetric) return;
    setDrillPage(nextPage);
    loadDrilldown(activeMetric, drillMonth, drillQuery, nextPage);
  };

  if (loading && !stats) {
    return (
      <div className="dashboard-loading">
        <div className="spinner"></div>
        <p>Loading dashboard...</p>
      </div>
    );
  }

  if (error && !stats) {
    return (
      <div className="dashboard-error">
        <p>Failed to load dashboard: {error}</p>
        <button type="button" onClick={() => loadStats(monthFilter)}>Retry</button>
      </div>
    );
  }

  if (!stats) return null;

  const isFiltered = monthFilter !== 'all';
  const f = stats.filtered;
  const periodTitle = f?.label || (monthFilter === '30d' ? 'Last 30 Days' : monthFilter);
  const drillMeta = activeMetric ? METRIC_META[activeMetric] : null;
  const drillPeriodLabel =
    drillMonth === '30d'
      ? 'Last 30 Days'
      : drillMonth === 'all'
      ? 'All Time'
      : stats.monthly_summary.find((m) => m.month === drillMonth)?.label || drillMonth;

  return (
    <div className="dashboard">
      <div className="dashboard-header dashboard-header-row">
        <div>
          <h1>Dashboard</h1>
          <p className="dashboard-desc">
            Viewing <strong>{periodTitle}</strong> — click any card or monthly row to inspect records
          </p>
        </div>

        <div className="dashboard-filter-bar">
          <label htmlFor="dashboard-month-filter" className="filter-label-inline">
            Period:
          </label>
          <select
            id="dashboard-month-filter"
            className="period-select"
            value={monthFilter}
            onChange={(e) => setMonthFilter(e.target.value)}
          >
            <option value="all">All Time</option>
            <option value="30d">Last 30 Days</option>
            {(stats.available_months || []).map((mk) => {
              const found = stats.monthly_summary?.find((m) => m.month === mk);
              return (
                <option key={mk} value={mk}>
                  {found?.label || mk} ({mk})
                </option>
              );
            })}
          </select>
          {loading && <span className="inline-refresh-pill">Updating...</span>}
        </div>
      </div>

      {/* Quick Period Chips for fast touch switching */}
      <div className="month-chips-strip" aria-label="Quick month filter">
        <button
          type="button"
          className={`tab-pill ${monthFilter === 'all' ? 'active' : ''}`}
          onClick={() => setMonthFilter('all')}
        >
          All Time
        </button>
        <button
          type="button"
          className={`tab-pill ${monthFilter === '30d' ? 'active' : ''}`}
          onClick={() => setMonthFilter('30d')}
        >
          Last 30 Days
        </button>
        {(stats.monthly_summary || []).slice(0, 4).map((m) => (
          <button
            key={m.month}
            type="button"
            className={`tab-pill ${monthFilter === m.month ? 'active' : ''}`}
            onClick={() => setMonthFilter(m.month)}
          >
            {m.label}
          </button>
        ))}
      </div>

      {/* Clickable Summary Cards */}
      <div className="stats-grid">
        <StatCard
          icon="👥"
          label={isFiltered ? `Users Joined (${periodTitle})` : 'Total Users'}
          value={isFiltered ? f.users_count : stats.total_users}
          subtitle={isFiltered ? `All time: ${stats.total_users.toLocaleString('en-IN')}` : 'Click to inspect all users'}
          color="#0B1B3D"
          onClick={() => openDrilldown('users')}
        />
        <StatCard
          icon="📅"
          label="New Users (30d)"
          value={stats.recent_users_30d}
          subtitle="Click to view last 30 days signups"
          color="#C5A059"
          onClick={() => openDrilldown('recent_users_30d', '30d')}
        />
        <StatCard
          icon="💰"
          label={`Payments Collected (${isFiltered ? periodTitle : 'Total'})`}
          value={fmtInr(isFiltered ? f.revenue_inr : stats.total_revenue_inr)}
          subtitle={`${isFiltered ? f.payments_count : stats.paid_payments_count} paid order${(isFiltered ? f.payments_count : stats.paid_payments_count) === 1 ? '' : 's'}`}
          color="#0F766E"
          onClick={() => openDrilldown('payments')}
        />
        <StatCard
          icon="📄"
          label={isFiltered ? `Documents (${periodTitle})` : 'Documents Generated'}
          value={isFiltered ? f.documents_count : stats.total_documents_generated}
          subtitle={isFiltered ? `All time: ${stats.total_documents_generated.toLocaleString('en-IN')}` : 'Click to view documents'}
          color="#112240"
          onClick={() => openDrilldown('documents')}
        />
        <StatCard
          icon="📋"
          label={isFiltered ? `Cases (${periodTitle})` : 'Total Cases'}
          value={isFiltered ? f.cases_count : stats.total_cases}
          subtitle={isFiltered ? `All time: ${stats.total_cases.toLocaleString('en-IN')}` : 'Click to view cases'}
          color="#1E4620"
          onClick={() => openDrilldown('cases')}
        />
        <StatCard
          icon="🎫"
          label={isFiltered ? `Credits Used (${periodTitle})` : 'Credits Consumed'}
          value={isFiltered ? f.credits_consumed : stats.total_credits_consumed}
          subtitle={isFiltered ? `All time: ${stats.total_credits_consumed.toLocaleString('en-IN')}` : 'Click to view credit deductions'}
          color="#8C6A29"
          onClick={() => openDrilldown('credits')}
        />
        <StatCard
          icon="💳"
          label={isFiltered ? `Transactions (${periodTitle})` : 'Transactions'}
          value={isFiltered ? f.transactions_count : stats.total_transactions}
          subtitle="Click to view full ledger"
          color="#7A1C1C"
          onClick={() => openDrilldown('transactions')}
        />
        <StatCard
          icon="💬"
          label="User Feedback"
          value={isFiltered ? f.feedbacks_count : (stats.total_feedbacks || 0)}
          subtitle={`${isFiltered ? f.open_feedbacks : (stats.open_feedbacks || 0)} pending reply`}
          color="#4338CA"
          onClick={() => openDrilldown('feedbacks')}
          actionHint="View & answer →"
        />
      </div>

      {/* Month-Wise Summary Table + Mobile Cards */}
      <div className="dashboard-table-card month-summary-card">
        <div className="section-card-head">
          <div>
            <h3 id="month-summary-title">Month-Wise Summary</h3>
            <p className="dashboard-desc">Select a month to filter the dashboard or click any number to drill down</p>
          </div>
          {isFiltered && (
            <button type="button" className="btn-secondary btn-sm" onClick={() => setMonthFilter('all')}>
              Reset to All Time
            </button>
          )}
        </div>

        {(stats.monthly_summary || []).length === 0 ? (
          <p className="no-data">No monthly records yet</p>
        ) : (
          <div className="table-wrapper" role="region" tabIndex={0} aria-labelledby="month-summary-title">
            <table className="data-table monthly-table">
              <thead>
                <tr>
                  <th>Month</th>
                  <th>New Users</th>
                  <th>Payments (₹)</th>
                  <th>Documents</th>
                  <th>Cases</th>
                  <th>Credits Used</th>
                  <th>Feedback</th>
                  <th>Filter</th>
                </tr>
              </thead>
              <tbody>
                {stats.monthly_summary.map((row) => {
                  const selected = monthFilter === row.month;
                  return (
                    <tr key={row.month} className={selected ? 'row-selected' : undefined}>
                      <th scope="row" className="month-row-head">{row.label}</th>
                      <td data-label="New Users">
                        <button type="button" className="cell-link-btn" onClick={() => openDrilldown('users', row.month)}>
                          {row.new_users}
                        </button>
                      </td>
                      <td data-label="Payments (₹)">
                        <button type="button" className="cell-link-btn revenue" onClick={() => openDrilldown('payments', row.month)}>
                          {fmtInr(row.revenue_inr)} ({row.payments_count})
                        </button>
                      </td>
                      <td data-label="Documents">
                        <button type="button" className="cell-link-btn" onClick={() => openDrilldown('documents', row.month)}>
                          {row.documents_generated}
                        </button>
                      </td>
                      <td data-label="Cases">
                        <button type="button" className="cell-link-btn" onClick={() => openDrilldown('cases', row.month)}>
                          {row.cases_created}
                        </button>
                      </td>
                      <td data-label="Credits Used">
                        <button type="button" className="cell-link-btn" onClick={() => openDrilldown('credits', row.month)}>
                          {row.credits_consumed}
                        </button>
                      </td>
                      <td data-label="Feedback">
                        <button type="button" className="cell-link-btn" onClick={() => openDrilldown('feedbacks', row.month)}>
                          {row.feedbacks_count}
                        </button>
                      </td>
                      <td data-label="Filter">
                        <button
                          type="button"
                          className={`btn-small ${selected ? 'btn-primary' : 'btn-plain'}`}
                          onClick={() => setMonthFilter(selected ? 'all' : row.month)}
                        >
                          {selected ? 'Selected ✓' : 'View'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="dashboard-tables">
        <div className="dashboard-table-card">
          <div className="section-card-head">
            <h3>Recent Users ({periodTitle})</h3>
            <button type="button" className="link-btn" onClick={() => openDrilldown('users')}>View All →</button>
          </div>
          {stats.recent_users.length === 0 ? (
            <p className="no-data">No users in {periodTitle}</p>
          ) : (
            <div className="table-scroll" role="region" tabIndex={0} aria-label="Recent Users">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Contact</th>
                    <th>Provider</th>
                    <th>Joined</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.recent_users.map((u) => (
                    <tr key={u.id}>
                      <td>{u.name || '—'}</td>
                      <td>{u.mobile || u.email || '—'}</td>
                      <td><span className={`badge badge-${u.provider}`}>{u.provider}</span></td>
                      <td>{fmtDate(u.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="dashboard-table-card">
          <div className="section-card-head">
            <h3>Recent Documents ({periodTitle})</h3>
            <button type="button" className="link-btn" onClick={() => openDrilldown('documents')}>View All →</button>
          </div>
          {stats.recent_applications.length === 0 ? (
            <p className="no-data">No documents in {periodTitle}</p>
          ) : (
            <div className="table-scroll" role="region" tabIndex={0} aria-label="Recent Documents">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Template</th>
                    <th>User</th>
                    <th>Format</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.recent_applications.map((a) => (
                    <tr key={a.id}>
                      <td>
                        <div>{a.template_name}</div>
                        <span className={`badge badge-lang-${a.language}`}>
                          {a.language === 'gu' ? 'ગુજરાતી' : 'English'}
                        </span>
                      </td>
                      <td>{a.user_name || a.user_mobile || '—'}</td>
                      <td><span className="badge">{(a.format || 'pdf').toUpperCase()}</span></td>
                      <td>{fmtDate(a.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Native top-layer Drilldown Modal (<dialog>) */}
      <dialog
        ref={drillDialogRef}
        className="drill-dialog"
        aria-labelledby="drill-dialog-title"
        closedby="any"
        onClose={() => setActiveMetric(null)}
        onPointerDown={(e) => {
          pressedOutsideRef.current = isPointerOutsideDialog(e);
        }}
        onPointerUp={(e) => {
          if (pressedOutsideRef.current && isPointerOutsideDialog(e)) {
            closeDrilldown();
          }
        }}
      >
        <div className="drill-dialog-header">
          <div>
            <h1 id="drill-dialog-title" className="drill-dialog-title">
              {drillMeta?.title || 'Details'}
            </h1>
            <p className="drill-dialog-sub">
              Period: <strong>{drillPeriodLabel}</strong>
              {drillData ? ` · ${drillData.total.toLocaleString('en-IN')} record${drillData.total === 1 ? '' : 's'}` : ''}
              {typeof drillData?.total_revenue_inr === 'number' && activeMetric === 'payments'
                ? ` · Total Collected: ${fmtInr(drillData.total_revenue_inr)}`
                : ''}
            </p>
          </div>
          <div className="drill-dialog-head-actions">
            {drillMeta?.route && (
              <button
                type="button"
                className="btn-secondary btn-sm"
                onClick={() => {
                  const dest = drillMeta.route!;
                  closeDrilldown();
                  navigate(dest);
                }}
              >
                {drillMeta.routeLabel}
              </button>
            )}
            <button
              type="button"
              className="modal-close"
              aria-label="Close details"
              onClick={closeDrilldown}
            >
              ✕
            </button>
          </div>
        </div>

        <form className="drill-search-row" onSubmit={handleDrillSearch}>
          <input
            type="search"
            value={drillInput}
            onChange={(e) => setDrillInput(e.target.value)}
            placeholder="Search records by name, mobile, email, plan, case, template..."
            aria-label="Search drilldown records"
            autoFocus
          />
          <button type="submit" className="btn-primary btn-sm">Search</button>
          {drillQuery && (
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => {
                setDrillInput('');
                setDrillQuery('');
                setDrillPage(0);
                if (activeMetric) loadDrilldown(activeMetric, drillMonth, '', 0);
              }}
            >
              Reset
            </button>
          )}
        </form>

        <div className="drill-dialog-body">
          {drillLoading ? (
            <div className="dashboard-loading" style={{ padding: '36px 12px' }}>
              <div className="spinner"></div>
              <p>Loading records...</p>
            </div>
          ) : drillErr ? (
            <p className="form-error">{drillErr}</p>
          ) : !drillData || drillData.items.length === 0 ? (
            <p className="no-data">No records found for this filter.</p>
          ) : (
            <div className="drill-list">
              {drillData.items.map((item) => (
                <div key={item.id || Math.random()} className="drill-item-card">
                  {(activeMetric === 'users' || activeMetric === 'recent_users_30d') && (
                    <>
                      <div className="drill-item-main">
                        <strong>{item.name || 'Unnamed Advocate'}</strong>
                        <span>{item.mobile ? `+91 ${item.mobile}` : ''} {item.email ? `· ${item.email}` : ''}</span>
                      </div>
                      <div className="drill-item-right">
                        <span className={`badge badge-${item.provider || 'mobile'}`}>{item.provider || 'user'}</span>
                        <span className="drill-item-date">{fmtDate(item.created_at)}</span>
                        {item.id && (
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => {
                              closeDrilldown();
                              navigate(`/users/${encodeURIComponent(item.id)}`);
                            }}
                          >
                            View Details →
                          </button>
                        )}
                      </div>
                    </>
                  )}

                  {activeMetric === 'payments' && (
                    <>
                      <div className="drill-item-main">
                        <strong>{item.plan_name || 'Credit Plan'} — {fmtInr(item.amount)}</strong>
                        <span>
                          {item.user_name || 'Advocate'} ({item.user_mobile || item.user_email || item.user_id})
                        </span>
                        {item.razorpay_payment_id && (
                          <span className="drill-sub-code">Payment ID: {item.razorpay_payment_id}</span>
                        )}
                      </div>
                      <div className="drill-item-right">
                        <span className="badge badge-published">+{item.credits || 0} credits</span>
                        <span className="drill-item-date">{fmtDate(item.created_at)}</span>
                      </div>
                    </>
                  )}

                  {activeMetric === 'documents' && (
                    <>
                      <div className="drill-item-main">
                        <strong>{item.template_name || item.filename || item.template_id}</strong>
                        <span>{item.user_name || item.user_mobile || item.user_id}</span>
                      </div>
                      <div className="drill-item-right">
                        <span className="badge">{(item.format || 'pdf').toUpperCase()} · {item.language === 'gu' ? 'GU' : 'EN'}</span>
                        <span className="drill-item-date">{fmtDate(item.created_at)}</span>
                      </div>
                    </>
                  )}

                  {activeMetric === 'cases' && (
                    <>
                      <div className="drill-item-main">
                        <strong>{item.nickname || item.party_name || item.case_number || 'Saved Case'}</strong>
                        <span>
                          {item.case_number ? `${item.case_number} · ` : ''}
                          {item.user_name || item.user_mobile || item.user_id}
                        </span>
                      </div>
                      <div className="drill-item-right">
                        <span className="badge">{item.status || 'active'}</span>
                        <span className="drill-item-date">{fmtDate(item.created_at)}</span>
                      </div>
                    </>
                  )}

                  {(activeMetric === 'credits' || activeMetric === 'transactions') && (
                    <>
                      <div className="drill-item-main">
                        <strong>{item.plan_name || item.description || item.type || 'Transaction'}</strong>
                        <span>{item.user_name || item.user_mobile || item.user_id}</span>
                      </div>
                      <div className="drill-item-right">
                        <span className="badge">
                          {Number(item.amount || 0) > 0 && item.type !== 'launch_promo_grant' ? `${fmtInr(item.amount)} · ` : ''}
                          {item.credits !== undefined ? `${item.credits > 0 ? `+${item.credits}` : item.credits} cr` : item.status}
                        </span>
                        <span className="drill-item-date">{fmtDate(item.created_at)}</span>
                      </div>
                    </>
                  )}

                  {activeMetric === 'feedbacks' && (
                    <>
                      <div className="drill-item-main">
                        <strong>{item.user_name || item.user_mobile || 'Advocate'} — {item.subject || item.category || 'Feedback'}</strong>
                        <span>{item.message}</span>
                      </div>
                      <div className="drill-item-right">
                        <span className={`badge-status ${item.status === 'replied' ? 'badge-published' : 'badge-draft'}`}>
                          {item.status === 'replied' ? 'Replied' : 'Pending'}
                        </span>
                        <span className="drill-item-date">{fmtDate(item.created_at)}</span>
                      </div>
                    </>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {drillData && drillData.total_pages > 1 && (
          <div className="drill-dialog-footer">
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={drillPage <= 0}
              onClick={() => changeDrillPage(drillPage - 1)}
            >
              ← Prev
            </button>
            <span className="drill-page-info">
              Page {drillPage + 1} of {drillData.total_pages}
            </span>
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={drillPage + 1 >= drillData.total_pages}
              onClick={() => changeDrillPage(drillPage + 1)}
            >
              Next →
            </button>
          </div>
        )}
      </dialog>
    </div>
  )
}
