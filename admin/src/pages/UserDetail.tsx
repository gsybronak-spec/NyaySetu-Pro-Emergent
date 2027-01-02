import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { adminApi } from '../lib/api'
import { useAdminAuth } from '../lib/auth'

type TabKey =
  | 'overview'
  | 'profile'
  | 'documents'
  | 'templates'
  | 'cases'
  | 'credits'
  | 'transactions'
  | 'payments'
  | 'feedback'
  | 'activity'
  | 'audit'

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: 'overview', label: 'Overview' },
  { key: 'profile', label: 'Personal Info' },
  { key: 'documents', label: 'Documents' },
  { key: 'templates', label: 'Templates' },
  { key: 'cases', label: 'Cases' },
  { key: 'credits', label: 'Credits' },
  { key: 'transactions', label: 'Transactions' },
  { key: 'payments', label: 'Payments' },
  { key: 'feedback', label: 'Feedback' },
  { key: 'activity', label: 'Activity' },
  { key: 'audit', label: 'Audit History' },
]

function fmtDateTime(iso?: string | null) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return String(iso)
  return d.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function fmtInr(val?: number | string | null) {
  const n = Number(val || 0)
  return `₹${n.toLocaleString('en-IN')}`
}

function statusBadgeClass(status?: string | null, active?: boolean) {
  const s = String(status || (active === false ? 'suspended' : 'active')).toLowerCase()
  if (s === 'active' || s === 'paid' || s === 'success' || s === 'completed' || s === 'captured' || s === 'replied') {
    return 'badge badge-active'
  }
  if (s === 'suspended' || s === 'banned' || s === 'failed' || s === 'revoked' || s === 'voided' || s === 'refunded') {
    return 'badge badge-disabled'
  }
  return 'badge'
}

export default function UserDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { admin } = useAdminAuth()
  const isSuperAdmin = admin?.role === 'super_admin'

  const [activeTab, setActiveTab] = useState<TabKey>('overview')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const [detail, setDetail] = useState<any>(null)
  const [wallet, setWallet] = useState<any>(null)

  const [tabLoading, setTabLoading] = useState(false)
  const [tabError, setTabError] = useState('')
  const [documents, setDocuments] = useState<{ items: any[]; total: number; page: number; total_pages: number }>({ items: [], total: 0, page: 1, total_pages: 1 })
  const [docSearch, setDocSearch] = useState('')
  const [templates, setTemplates] = useState<any[]>([])
  const [casesData, setCasesData] = useState<{ items: any[]; total: number; page: number; total_pages: number }>({ items: [], total: 0, page: 1, total_pages: 1 })
  const [txnsData, setTxnsData] = useState<{ items: any[]; total: number; page: number; total_pages: number }>({ items: [], total: 0, page: 1, total_pages: 1 })
  const [txnFilter, setTxnFilter] = useState<'all' | 'credit' | 'debit'>('all')
  const [txnStart, setTxnStart] = useState('')
  const [txnEnd, setTxnEnd] = useState('')
  const [paymentsData, setPaymentsData] = useState<any>(null)
  const [feedbackItems, setFeedbackItems] = useState<any[]>([])
  const [activityData, setActivityData] = useState<{ items: any[]; total: number; page: number; total_pages: number }>({ items: [], total: 0, page: 1, total_pages: 1 })
  const [auditData, setAuditData] = useState<{ items: any[]; total: number }>({ items: [], total: 0 })

  // Profile edit state
  const [editingProfile, setEditingProfile] = useState(false)
  const [profileForm, setProfileForm] = useState({
    name: '',
    email: '',
    mobile: '',
    user_type: '',
    state: '',
    district: '',
    bar_council_number: '',
  })
  const [profileSaving, setProfileSaving] = useState(false)

  // Confirmation modal state for sensitive actions
  const [actionModal, setActionModal] = useState<null | 'credit' | 'suspend' | 'activate' | 'ban'>(null)
  const [creditAmount, setCreditAmount] = useState('')
  const [creditMode, setCreditMode] = useState<'credit' | 'debit'>('credit')
  const [creditRef, setCreditRef] = useState('')
  const [actionReason, setActionReason] = useState('')
  const [actionConfirmed, setActionConfirmed] = useState(false)
  const [actionSubmitting, setActionSubmitting] = useState(false)
  const [actionError, setActionError] = useState('')

  const showToast = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast(''), 4000)
  }

  const loadCore = useCallback(async () => {
    if (!id || !isSuperAdmin) return
    setLoading(true)
    setError('')
    try {
      const [uRes, wRes] = await Promise.all([
        adminApi.getUser(id),
        adminApi.getUserWallet(id),
      ])
      setDetail(uRes)
      setWallet(wRes)
      const u = uRes.user || uRes.profile || {}
      setProfileForm({
        name: u.name || '',
        email: u.email || '',
        mobile: u.mobile || '',
        user_type: u.user_type || '',
        state: u.state || '',
        district: u.district || '',
        bar_council_number: u.bar_council_number || u.bar_council_no || '',
      })
    } catch (err: any) {
      setError(err.message || 'Failed to load user details')
    } finally {
      setLoading(false)
    }
  }, [id, isSuperAdmin])

  useEffect(() => {
    loadCore()
  }, [loadCore])

  const loadTabData = useCallback(
    async (tab: TabKey, page = 1) => {
      if (!id || !isSuperAdmin) return
      if (tab === 'overview' || tab === 'profile') return
      setTabLoading(true)
      setTabError('')
      try {
        if (tab === 'documents') {
          const res = await adminApi.listApplications({ user_id: id, q: docSearch.trim() || undefined, page, page_size: 20 })
          setDocuments({ items: res.items || [], total: res.total || 0, page: res.page || 1, total_pages: res.total_pages || 1 })
        } else if (tab === 'templates') {
          const res = await adminApi.getUserTemplates(id)
          setTemplates(res.items || [])
        } else if (tab === 'cases') {
          const res = await adminApi.listCases({ user_id: id, page, page_size: 20 })
          setCasesData({ items: res.items || res.cases || [], total: res.total || 0, page: res.page || 1, total_pages: res.total_pages || 1 })
        } else if (tab === 'credits' || tab === 'transactions') {
          const res = await adminApi.getUserWalletTransactions(id, {
            page,
            page_size: 25,
            credit_debit: txnFilter,
            start_date: txnStart || undefined,
            end_date: txnEnd || undefined,
          })
          setTxnsData({ items: res.items || [], total: res.total || 0, page: res.page || 1, total_pages: res.total_pages || 1 })
        } else if (tab === 'payments') {
          const res = await adminApi.getUserPayments(id, { page, page_size: 25 })
          setPaymentsData(res)
        } else if (tab === 'feedback') {
          const res = await adminApi.getUserFeedback(id)
          setFeedbackItems(res.items || [])
        } else if (tab === 'activity') {
          const res = await adminApi.getUserActivity(id, { page, page_size: 30 })
          setActivityData({ items: res.items || [], total: res.total || 0, page: res.page || 1, total_pages: res.total_pages || 1 })
        } else if (tab === 'audit') {
          const res = await adminApi.listAuditLogs({ entity_id: id, limit: 100 })
          setAuditData({ items: res.items || [], total: res.total || 0 })
        }
      } catch (err: any) {
        setTabError(err.message || `Failed to load ${tab}`)
      } finally {
        setTabLoading(false)
      }
    },
    [id, isSuperAdmin, docSearch, txnFilter, txnStart, txnEnd]
  )

  useEffect(() => {
    loadTabData(activeTab, 1)
  }, [activeTab, loadTabData])

  const openAction = (kind: 'credit' | 'suspend' | 'activate' | 'ban') => {
    setActionError('')
    setActionReason('')
    setActionConfirmed(false)
    setCreditAmount('')
    setCreditRef('')
    setCreditMode('credit')
    setActionModal(kind)
  }

  const submitAction = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!id || !actionModal) return
    setActionError('')
    if (!actionReason.trim()) {
      setActionError('Reason is mandatory for this action.')
      return
    }
    if (!actionConfirmed) {
      setActionError('Please check the confirmation box before proceeding.')
      return
    }

    setActionSubmitting(true)
    try {
      if (actionModal === 'credit') {
        const parsed = parseInt(creditAmount, 10)
        if (!Number.isFinite(parsed) || parsed <= 0) {
          setActionError('Enter a valid positive integer credit amount.')
          setActionSubmitting(false)
          return
        }
        const signed = creditMode === 'debit' ? -parsed : parsed
        await adminApi.adjustUserWallet(id, {
          amount: signed,
          reason: actionReason.trim(),
          reference: creditRef.trim() || undefined,
        })
        showToast(`Wallet ${creditMode === 'debit' ? 'debited' : 'credited'} by ${parsed} credits.`)
      } else if (actionModal === 'suspend') {
        await adminApi.suspendUser(id, actionReason.trim())
        showToast('User account suspended.')
      } else if (actionModal === 'activate') {
        await adminApi.activateUser(id, actionReason.trim())
        showToast('User account activated.')
      } else if (actionModal === 'ban') {
        await adminApi.banUser(id, actionReason.trim())
        showToast('User account banned.')
      }
      setActionModal(null)
      await loadCore()
      if (activeTab !== 'overview' && activeTab !== 'profile') {
        await loadTabData(activeTab, 1)
      }
    } catch (err: any) {
      setActionError(err.message || 'Action failed')
    } finally {
      setActionSubmitting(false)
    }
  }

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!id) return
    setProfileSaving(true)
    setError('')
    try {
      await adminApi.updateUser(id, {
        name: profileForm.name.trim() || null,
        email: profileForm.email.trim() || null,
        mobile: profileForm.mobile.trim() || null,
        user_type: profileForm.user_type.trim() || null,
        state: profileForm.state.trim() || null,
        district: profileForm.district.trim() || null,
        bar_council_number: profileForm.bar_council_number.trim() || null,
      })
      setEditingProfile(false)
      showToast('User profile updated and logged in audit trail.')
      await loadCore()
    } catch (err: any) {
      setError(err.message || 'Failed to update profile')
    } finally {
      setProfileSaving(false)
    }
  }

  if (!isSuperAdmin) {
    return (
      <div className="dashboard">
        <div className="dashboard-error">
          <h3>Super Admin Access Required</h3>
          <p>Only authorized Super Admins can view individual user profiles and perform account or wallet actions.</p>
          <button type="button" onClick={() => navigate('/dashboard')}>Back to Dashboard</button>
        </div>
      </div>
    )
  }

  if (loading) {
    return (
      <div className="dashboard-loading">
        <div className="spinner"></div>
        <p>Loading user profile…</p>
      </div>
    )
  }

  if (error && !detail) {
    return (
      <div className="dashboard">
        <div className="dashboard-error">
          <p>{error}</p>
          <button type="button" onClick={() => navigate('/users')}>← Back to Users</button>
        </div>
      </div>
    )
  }

  const u = detail?.user || detail?.profile || {}
  const statusStr = String(u.status || (u.active === false ? 'suspended' : 'active')).toLowerCase()
  const isActive = u.active !== false && statusStr !== 'suspended' && statusStr !== 'banned'

  return (
    <div className="dashboard user-detail-page">
      <div className="user-detail-topbar">
        <button type="button" className="btn-ghost btn-sm" onClick={() => navigate('/users')}>
          ← Back to Users
        </button>
        <div className="user-detail-quick-actions">
          <button type="button" className="btn-primary btn-sm" onClick={() => openAction('credit')}>
            ± Adjust Credits
          </button>
          {isActive ? (
            <button type="button" className="btn-small btn-danger" onClick={() => openAction('suspend')}>
              Suspend Account
            </button>
          ) : (
            <button type="button" className="btn-small btn-success" onClick={() => openAction('activate')}>
              Activate Account
            </button>
          )}
          {statusStr !== 'banned' && (
            <button type="button" className="btn-small btn-danger" onClick={() => openAction('ban')}>
              Ban Account
            </button>
          )}
        </div>
      </div>

      {toast && <div className="ud-toast">{toast}</div>}
      {error && <p className="form-error">{error}</p>}

      <div className="dashboard-table-card ud-hero">
        <div className="ud-hero-left">
          <h1>{u.name || 'Unnamed Advocate'}</h1>
          <p className="dashboard-desc">
            {u.mobile ? `+91 ${u.mobile}` : 'No mobile'} · {u.email || 'No email'} · ID: <code>{u.id}</code>
          </p>
        </div>
        <div className="ud-hero-right">
          <span className={statusBadgeClass(statusStr, isActive)}>{statusStr.toUpperCase()}</span>
          {u.provider && <span className={`badge badge-${u.provider}`}>{u.provider}</span>}
        </div>
      </div>

      <div className="ud-tabs" role="tablist" aria-label="User detail sections">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={activeTab === t.key}
            className={`tab-pill ${activeTab === t.key ? 'active' : ''}`}
            onClick={() => setActiveTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="dashboard-table-card">
        {tabError && <p className="form-error">{tabError}</p>}

        {activeTab === 'overview' && (
          <>
            <div className="user-detail-stats">
              <div><strong>{wallet?.balance ?? detail?.wallet_balance ?? 0}</strong><span>Wallet Balance</span></div>
              <div><strong>{wallet?.free_credits_granted ?? 0}</strong><span>Free Credits Granted</span></div>
              <div><strong>{wallet?.total_credits_earned ?? 0}</strong><span>Total Earned</span></div>
              <div><strong>{wallet?.total_credits_consumed ?? detail?.total_credits_used ?? 0}</strong><span>Credits Used</span></div>
              <div><strong>{detail?.cases_count ?? 0}</strong><span>Cases</span></div>
              <div><strong>{detail?.applications_count ?? 0}</strong><span>Documents</span></div>
              <div><strong>{detail?.transactions_count ?? 0}</strong><span>Transactions</span></div>
            </div>

            <div className="ud-split-grid">
              <div>
                <h4>Recent Cases</h4>
                {(detail?.recent_activity?.recent_cases || []).length === 0 ? (
                  <p className="no-data">No cases yet</p>
                ) : (
                  <ul className="ud-mini-list">
                    {detail.recent_activity.recent_cases.map((c: any) => (
                      <li key={c.id || c.case_number}>
                        <strong>{c.nickname || c.party_name || c.case_number || 'Case'}</strong>
                        <span>{c.case_number || '—'} · {fmtDateTime(c.created_at)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <h4>Recent Documents</h4>
                {(detail?.recent_activity?.recent_applications || []).length === 0 ? (
                  <p className="no-data">No documents generated yet</p>
                ) : (
                  <ul className="ud-mini-list">
                    {detail.recent_activity.recent_applications.map((a: any) => (
                      <li key={a.id}>
                        <strong>{a.template_name || a.template_id}</strong>
                        <span>{String(a.format || 'pdf').toUpperCase()} · {fmtDateTime(a.created_at)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </>
        )}

        {activeTab === 'profile' && (
          <div>
            <div className="section-card-head">
              <h3>Personal & Professional Information</h3>
              {!editingProfile ? (
                <button type="button" className="btn-secondary btn-sm" onClick={() => setEditingProfile(true)}>
                  Edit Profile
                </button>
              ) : (
                <button type="button" className="btn-ghost btn-sm" onClick={() => setEditingProfile(false)}>
                  Cancel
                </button>
              )}
            </div>

            {!editingProfile ? (
              <div className="user-detail-grid">
                <div><strong>Name</strong><span>{u.name || '—'}</span></div>
                <div><strong>Mobile</strong><span>{u.mobile || '—'}</span></div>
                <div><strong>Email</strong><span>{u.email || '—'}</span></div>
                <div><strong>Role / Type</strong><span>{u.user_type || u.role || '—'}</span></div>
                <div><strong>Bar Council No.</strong><span>{u.bar_council_number || u.bar_council_no || '—'}</span></div>
                <div><strong>State</strong><span>{u.state || '—'}</span></div>
                <div><strong>District</strong><span>{u.district || '—'}</span></div>
                <div><strong>Provider</strong><span>{u.provider || '—'}</span></div>
                <div><strong>Referral Code</strong><span>{u.referral_code || '—'}</span></div>
                <div><strong>Referred By</strong><span>{u.referred_by || '—'}</span></div>
                <div><strong>Language</strong><span>{u.language_pref || '—'}</span></div>
                <div><strong>Profile Completed</strong><span>{u.profile_completed ? 'Yes' : 'No'}</span></div>
                <div><strong>Registered At</strong><span>{fmtDateTime(u.created_at)}</span></div>
                <div><strong>Last Updated</strong><span>{fmtDateTime(u.updated_at)}</span></div>
                <div><strong>Disabled At</strong><span>{fmtDateTime(u.disabled_at)}</span></div>
                <div><strong>Enabled At</strong><span>{fmtDateTime(u.enabled_at)}</span></div>
              </div>
            ) : (
              <form className="ud-form" onSubmit={saveProfile}>
                <div className="user-detail-grid">
                  <label><strong>Name</strong><input value={profileForm.name} onChange={(e) => setProfileForm({ ...profileForm, name: e.target.value })} /></label>
                  <label><strong>Email</strong><input type="email" value={profileForm.email} onChange={(e) => setProfileForm({ ...profileForm, email: e.target.value })} /></label>
                  <label><strong>Mobile</strong><input value={profileForm.mobile} onChange={(e) => setProfileForm({ ...profileForm, mobile: e.target.value })} /></label>
                  <label><strong>User Type</strong><input value={profileForm.user_type} onChange={(e) => setProfileForm({ ...profileForm, user_type: e.target.value })} /></label>
                  <label><strong>Bar Council No.</strong><input value={profileForm.bar_council_number} onChange={(e) => setProfileForm({ ...profileForm, bar_council_number: e.target.value })} /></label>
                  <label><strong>State</strong><input value={profileForm.state} onChange={(e) => setProfileForm({ ...profileForm, state: e.target.value })} /></label>
                  <label><strong>District</strong><input value={profileForm.district} onChange={(e) => setProfileForm({ ...profileForm, district: e.target.value })} /></label>
                </div>
                <p className="dashboard-desc">Credentials, passwords, OTP, and tokens cannot be viewed or modified here.</p>
                <div className="user-detail-actions">
                  <button type="submit" className="btn-primary btn-sm" disabled={profileSaving}>
                    {profileSaving ? 'Saving…' : 'Save Changes'}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        {activeTab === 'documents' && (
          <div>
            <form className="users-search" onSubmit={(e) => { e.preventDefault(); loadTabData('documents', 1) }}>
              <input type="text" placeholder="Search documents by template or filename…" value={docSearch} onChange={(e) => setDocSearch(e.target.value)} />
              <button type="submit">Search</button>
            </form>
            {tabLoading ? <p>Loading documents…</p> : documents.items.length === 0 ? <p className="no-data">No documents found for this user.</p> : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead><tr><th>Template</th><th>Language</th><th>Format</th><th>Filename</th><th>Created</th></tr></thead>
                  <tbody>
                    {documents.items.map((a) => (
                      <tr key={a.id}>
                        <td>{a.template_name || a.template_id}</td>
                        <td>{a.language === 'gu' ? 'Gujarati' : 'English'}</td>
                        <td><span className="badge">{String(a.format || 'pdf').toUpperCase()}</span></td>
                        <td>{a.filename || '—'}</td>
                        <td>{fmtDateTime(a.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {documents.total_pages > 1 && (
              <div className="drill-dialog-footer">
                <button type="button" className="btn-secondary btn-sm" disabled={documents.page <= 1} onClick={() => loadTabData('documents', documents.page - 1)}>← Prev</button>
                <span>Page {documents.page} of {documents.total_pages} ({documents.total})</span>
                <button type="button" className="btn-secondary btn-sm" disabled={documents.page >= documents.total_pages} onClick={() => loadTabData('documents', documents.page + 1)}>Next →</button>
              </div>
            )}
          </div>
        )}

        {activeTab === 'templates' && (
          tabLoading ? <p>Loading template usage…</p> : templates.length === 0 ? <p className="no-data">No templates used by this user yet.</p> : (
            <div className="table-scroll">
              <table className="data-table">
                <thead><tr><th>Template</th><th>Generated</th><th>Drafts</th><th>Languages</th><th>Formats</th><th>Last Used</th></tr></thead>
                <tbody>
                  {templates.map((t) => (
                    <tr key={t.template_id}>
                      <td><strong>{t.template_name}</strong><div className="drill-sub-code">{t.template_id}</div></td>
                      <td>{t.generated_count}</td>
                      <td>{t.draft_count}</td>
                      <td>{(t.languages || []).join(', ') || '—'}</td>
                      <td>{(t.formats || []).join(', ') || '—'}</td>
                      <td>{fmtDateTime(t.last_used_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}

        {activeTab === 'cases' && (
          <div>
            {tabLoading ? <p>Loading cases…</p> : casesData.items.length === 0 ? <p className="no-data">No cases created by this user.</p> : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead><tr><th>Title / Nickname</th><th>Case No.</th><th>Category</th><th>Status</th><th>Created</th></tr></thead>
                  <tbody>
                    {casesData.items.map((c) => (
                      <tr key={c.id}>
                        <td>{c.nickname || c.party_name || '—'}</td>
                        <td>{c.case_number || '—'}</td>
                        <td>{c.category || c.case_type || '—'}</td>
                        <td><span className={statusBadgeClass(c.status)}>{c.status || 'active'}</span></td>
                        <td>{fmtDateTime(c.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {casesData.total_pages > 1 && (
              <div className="drill-dialog-footer">
                <button type="button" className="btn-secondary btn-sm" disabled={casesData.page <= 1} onClick={() => loadTabData('cases', casesData.page - 1)}>← Prev</button>
                <span>Page {casesData.page} of {casesData.total_pages} ({casesData.total})</span>
                <button type="button" className="btn-secondary btn-sm" disabled={casesData.page >= casesData.total_pages} onClick={() => loadTabData('cases', casesData.page + 1)}>Next →</button>
              </div>
            )}
          </div>
        )}

        {(activeTab === 'credits' || activeTab === 'transactions') && (
          <div>
            {activeTab === 'credits' && (
              <div className="user-detail-stats" style={{ marginBottom: 16 }}>
                <div><strong>{wallet?.balance ?? 0}</strong><span>Current Balance</span></div>
                <div><strong>{wallet?.free_credits_granted ?? 0}</strong><span>Free Credits</span></div>
                <div><strong>{wallet?.total_credits_earned ?? 0}</strong><span>Total Earned</span></div>
                <div><strong>{wallet?.total_credits_consumed ?? 0}</strong><span>Total Used</span></div>
              </div>
            )}
            <div className="ud-filter-row">
              <select value={txnFilter} onChange={(e) => setTxnFilter(e.target.value as any)}>
                <option value="all">All (Credits & Debits)</option>
                <option value="credit">Credits only (+)</option>
                <option value="debit">Debits only (-)</option>
              </select>
              <input type="date" value={txnStart} onChange={(e) => setTxnStart(e.target.value)} aria-label="Start date" />
              <input type="date" value={txnEnd} onChange={(e) => setTxnEnd(e.target.value)} aria-label="End date" />
              <button type="button" className="btn-secondary btn-sm" onClick={() => loadTabData(activeTab, 1)}>Apply</button>
              <button type="button" className="btn-primary btn-sm" onClick={() => openAction('credit')}>± Adjust Credits</button>
            </div>
            {tabLoading ? <p>Loading transactions…</p> : txnsData.items.length === 0 ? <p className="no-data">No transactions recorded for this user.</p> : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead><tr><th>Date</th><th>Type</th><th>Credits</th><th>Amount</th><th>Balance</th><th>Reason / Ref</th><th>Status</th></tr></thead>
                  <tbody>
                    {txnsData.items.map((t) => (
                      <tr key={t.id}>
                        <td>{fmtDateTime(t.created_at)}</td>
                        <td>{t.type || '—'}</td>
                        <td><strong>{Number(t.credits || 0) > 0 ? `+${t.credits}` : t.credits ?? 0}</strong></td>
                        <td>{Number(t.amount || 0) > 0 ? fmtInr(t.amount) : '—'}</td>
                        <td>{t.balance_before !== undefined && t.balance_after !== undefined ? `${t.balance_before} → ${t.balance_after}` : '—'}</td>
                        <td>{t.reason || t.description || t.plan_name || t.razorpay_payment_id || '—'}</td>
                        <td><span className={statusBadgeClass(t.status)}>{t.status || '—'}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {txnsData.total_pages > 1 && (
              <div className="drill-dialog-footer">
                <button type="button" className="btn-secondary btn-sm" disabled={txnsData.page <= 1} onClick={() => loadTabData(activeTab, txnsData.page - 1)}>← Prev</button>
                <span>Page {txnsData.page} of {txnsData.total_pages} ({txnsData.total})</span>
                <button type="button" className="btn-secondary btn-sm" disabled={txnsData.page >= txnsData.total_pages} onClick={() => loadTabData(activeTab, txnsData.page + 1)}>Next →</button>
              </div>
            )}
          </div>
        )}

        {activeTab === 'payments' && (
          tabLoading ? <p>Loading payments…</p> : !paymentsData || ((paymentsData.orders || []).length === 0 && (paymentsData.transactions || []).length === 0) ? (
            <p className="no-data">No payment orders or payment transactions found for this user.</p>
          ) : (
            <div>
              <p className="dashboard-desc" style={{ marginBottom: 12 }}>
                Total Verified Paid: <strong>{fmtInr(paymentsData.total_paid_inr)}</strong> · Orders: {paymentsData.total_orders || 0} · Payment Txns: {paymentsData.total_transactions || 0}
              </p>
              {(paymentsData.transactions || []).length > 0 && (
                <>
                  <h4 style={{ margin: '8px 0' }}>Payment & Refund Transactions</h4>
                  <div className="table-scroll">
                    <table className="data-table">
                      <thead><tr><th>Date</th><th>Plan / Type</th><th>Amount</th><th>Credits</th><th>Order / Payment ID</th><th>Status</th></tr></thead>
                      <tbody>
                        {(paymentsData.transactions || []).map((t: any) => (
                          <tr key={t.id}>
                            <td>{fmtDateTime(t.created_at)}</td>
                            <td>{t.plan_name || t.type || 'Payment'}</td>
                            <td>{fmtInr(t.amount)}</td>
                            <td>{t.credits ?? 0}</td>
                            <td>
                              {t.razorpay_order_id && <div className="drill-sub-code">Order: {t.razorpay_order_id}</div>}
                              {t.razorpay_payment_id && <div className="drill-sub-code">Pay: {t.razorpay_payment_id}</div>}
                              {!t.razorpay_order_id && !t.razorpay_payment_id && '—'}
                            </td>
                            <td><span className={statusBadgeClass(t.status)}>{t.status || '—'}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
              {(paymentsData.orders || []).length > 0 && (
                <>
                  <h4 style={{ margin: '16px 0 8px' }}>Payment Orders</h4>
                  <div className="table-scroll">
                    <table className="data-table">
                      <thead><tr><th>Date</th><th>Order ID</th><th>Plan</th><th>Amount</th><th>Status</th></tr></thead>
                      <tbody>
                        {(paymentsData.orders || []).map((o: any) => (
                          <tr key={o.id}>
                            <td>{fmtDateTime(o.created_at || o.updated_at)}</td>
                            <td><span className="drill-sub-code">{o.razorpay_order_id || o.order_id || o.id}</span></td>
                            <td>{o.plan_name || o.plan_id || '—'}</td>
                            <td>{fmtInr(o.amount)}</td>
                            <td><span className={statusBadgeClass(o.status)}>{o.status || '—'}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
              {paymentsData.total_pages > 1 && (
                <div className="drill-dialog-footer">
                  <button type="button" className="btn-secondary btn-sm" disabled={paymentsData.page <= 1} onClick={() => loadTabData('payments', paymentsData.page - 1)}>← Prev</button>
                  <span>Page {paymentsData.page} of {paymentsData.total_pages}</span>
                  <button type="button" className="btn-secondary btn-sm" disabled={paymentsData.page >= paymentsData.total_pages} onClick={() => loadTabData('payments', paymentsData.page + 1)}>Next →</button>
                </div>
              )}
            </div>
          )
        )}

        {activeTab === 'feedback' && (
          tabLoading ? <p>Loading feedback…</p> : feedbackItems.length === 0 ? <p className="no-data">No feedback submitted by this user.</p> : (
            <ul className="ud-mini-list">
              {feedbackItems.map((fb) => (
                <li key={fb.id}>
                  <div className="section-card-head">
                    <strong>{fb.subject || fb.category || 'Feedback'}</strong>
                    <span className={statusBadgeClass(fb.status)}>{fb.status || 'open'}</span>
                  </div>
                  <p>{fb.message}</p>
                  {fb.admin_reply && <p className="dashboard-desc"><strong>Admin reply:</strong> {fb.admin_reply} ({fmtDateTime(fb.replied_at)})</p>}
                  <span className="drill-item-date">{fmtDateTime(fb.created_at)}</span>
                </li>
              ))}
            </ul>
          )
        )}

        {activeTab === 'activity' && (
          <div>
            {tabLoading ? <p>Loading activity…</p> : activityData.items.length === 0 ? <p className="no-data">No activity recorded for this user yet.</p> : (
              <ul className="ud-mini-list">
                {activityData.items.map((ev) => (
                  <li key={ev.id}>
                    <div className="section-card-head">
                      <strong>{ev.title}</strong>
                      <span className="badge">{ev.type}</span>
                    </div>
                    <span>{ev.detail || '—'} · {fmtDateTime(ev.timestamp)}</span>
                  </li>
                ))}
              </ul>
            )}
            {activityData.total_pages > 1 && (
              <div className="drill-dialog-footer">
                <button type="button" className="btn-secondary btn-sm" disabled={activityData.page <= 1} onClick={() => loadTabData('activity', activityData.page - 1)}>← Prev</button>
                <span>Page {activityData.page} of {activityData.total_pages} ({activityData.total})</span>
                <button type="button" className="btn-secondary btn-sm" disabled={activityData.page >= activityData.total_pages} onClick={() => loadTabData('activity', activityData.page + 1)}>Next →</button>
              </div>
            )}
          </div>
        )}

        {activeTab === 'audit' && (
          tabLoading ? <p>Loading audit history…</p> : auditData.items.length === 0 ? <p className="no-data">No admin audit actions recorded for this user.</p> : (
            <div className="table-scroll">
              <table className="data-table">
                <thead><tr><th>Timestamp</th><th>Action</th><th>Admin</th><th>Reason</th><th>Change</th></tr></thead>
                <tbody>
                  {auditData.items.map((e) => (
                    <tr key={e.id}>
                      <td>{fmtDateTime(e.timestamp || e.created_at)}</td>
                      <td><span className="badge badge-audit">{e.action}</span></td>
                      <td>{e.admin_email || e.admin_id || 'system'}</td>
                      <td>{e.reason || '—'}</td>
                      <td className="audit-meta">
                        {e.old_value ? `Old: ${JSON.stringify(e.old_value)} ` : ''}
                        {e.new_value ? `New: ${JSON.stringify(e.new_value)}` : ''}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}
      </div>

      {actionModal && (
        <div className="ud-modal-backdrop" role="dialog" aria-modal="true" aria-label="Confirm admin action">
          <div className="ud-modal-card">
            <h3>
              {actionModal === 'credit' && 'Adjust Wallet Credits'}
              {actionModal === 'suspend' && 'Suspend User Account'}
              {actionModal === 'activate' && 'Activate User Account'}
              {actionModal === 'ban' && 'Ban User Account'}
            </h3>
            <p className="dashboard-desc">Target: <strong>{u.name || u.mobile || u.email || u.id}</strong>. All actions are recorded in the immutable audit trail.</p>
            <form onSubmit={submitAction} className="ud-form">
              {actionModal === 'credit' && (
                <>
                  <label>
                    <strong>Action Type</strong>
                    <select value={creditMode} onChange={(e) => setCreditMode(e.target.value as any)}>
                      <option value="credit">Add Credits (+)</option>
                      <option value="debit">Deduct Credits (-)</option>
                    </select>
                  </label>
                  <label>
                    <strong>Credits Amount *</strong>
                    <input type="number" min={1} step={1} required value={creditAmount} onChange={(e) => setCreditAmount(e.target.value)} placeholder="e.g. 5" />
                  </label>
                  <label>
                    <strong>Reference (optional)</strong>
                    <input type="text" value={creditRef} onChange={(e) => setCreditRef(e.target.value)} placeholder="Ticket / Order reference" />
                  </label>
                </>
              )}
              <label>
                <strong>Reason (Mandatory) *</strong>
                <textarea rows={3} required value={actionReason} onChange={(e) => setActionReason(e.target.value)} placeholder="Enter clear administrative reason…" />
              </label>
              <label className="ud-confirm-check">
                <input type="checkbox" checked={actionConfirmed} onChange={(e) => setActionConfirmed(e.target.checked)} />
                <span>I confirm this sensitive action for <strong>{u.name || u.id}</strong>.</span>
              </label>
              {actionError && <p className="form-error">{actionError}</p>}
              <div className="user-detail-actions">
                <button type="button" className="btn-ghost btn-sm" onClick={() => setActionModal(null)}>Cancel</button>
                <button type="submit" className={actionModal === 'ban' || actionModal === 'suspend' ? 'btn-small btn-danger' : 'btn-primary btn-sm'} disabled={actionSubmitting}>
                  {actionSubmitting ? 'Processing…' : 'Confirm & Execute'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
