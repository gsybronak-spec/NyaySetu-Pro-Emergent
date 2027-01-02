import React, { useEffect, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { adminApi } from '../lib/api'
import { useAdminAuth } from '../lib/auth'

interface AdminUser {
  id: string;
  name: string | null;
  mobile: string | null;
  email: string | null;
  provider: string | null;
  user_type?: string | null;
  status?: string | null;
  created_at?: string;
  active?: boolean;
}

const PAGE_SIZE = 25

export default function Users() {
  const navigate = useNavigate()
  const { admin } = useAdminAuth()
  const isSuperAdmin = admin?.role === 'super_admin'

  const [items, setItems] = useState<AdminUser[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [q, setQ] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [providerFilter, setProviderFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback((query: string, st: string, prov: string, pg: number) => {
    if (!isSuperAdmin) return
    setLoading(true)
    setError('')
    adminApi.listUsers({
      q: query || undefined,
      status: st,
      provider: prov,
      page: pg,
      page_size: PAGE_SIZE,
    })
      .then((res) => {
        setItems(res.items || [])
        setTotal(res.total || 0)
        setPage(res.page || pg)
        setTotalPages(res.total_pages || 1)
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [isSuperAdmin])

  useEffect(() => {
    load(q, statusFilter, providerFilter, page)
  }, [load, q, statusFilter, providerFilter, page])

  const submitSearch = (e: React.FormEvent) => {
    e.preventDefault()
    setPage(1)
    setQ(searchInput.trim())
  }

  if (!isSuperAdmin) {
    return (
      <div className="dashboard">
        <div className="dashboard-error">
          <h3>Super Admin Access Required</h3>
          <p>Only authorized Super Admins can access the Users Directory.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="dashboard">
      <div className="dashboard-header">
        <h1>Users Directory</h1>
        <p className="dashboard-desc">
          {total} platform user{total === 1 ? '' : 's'} · click View Details for full profile, credits, payments, documents, and audit history
        </p>
      </div>

      <form className="users-search" onSubmit={submitSearch}>
        <input
          type="text"
          placeholder="Search by name, mobile, email, Bar Council No. or ID…"
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
        />
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}>
          <option value="all">All Statuses</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
          <option value="banned">Banned</option>
        </select>
        <select value={providerFilter} onChange={(e) => { setProviderFilter(e.target.value); setPage(1) }}>
          <option value="all">All Providers</option>
          <option value="mobile">Mobile</option>
          <option value="email">Email</option>
          <option value="google">Google</option>
        </select>
        <button type="submit">Search</button>
        {(q || statusFilter !== 'all' || providerFilter !== 'all') && (
          <button
            type="button"
            className="btn-ghost"
            onClick={() => {
              setQ('')
              setSearchInput('')
              setStatusFilter('all')
              setProviderFilter('all')
              setPage(1)
            }}
          >
            Clear
          </button>
        )}
      </form>

      {error && (
        <div className="dashboard-error">
          <p>Failed to load users: {error}</p>
          <button type="button" onClick={() => load(q, statusFilter, providerFilter, page)}>Retry</button>
        </div>
      )}

      {loading ? (
        <div className="dashboard-loading"><div className="spinner"></div><p>Loading users…</p></div>
      ) : (
        <div className="dashboard-table-card">
          {items.length === 0 ? (
            <p className="no-data">{q ? `No users match "${q}"` : 'No users found'}</p>
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Contact</th>
                    <th>Provider</th>
                    <th>Joined</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((u) => {
                    const st = String(u.status || (u.active === false ? 'suspended' : 'active')).toLowerCase()
                    const isActive = u.active !== false && st !== 'suspended' && st !== 'banned'
                    return (
                      <tr key={u.id}>
                        <td>
                          <button type="button" className="link-btn" onClick={() => navigate(`/users/${encodeURIComponent(u.id)}`)}>
                            {u.name || 'Unnamed Advocate'}
                          </button>
                        </td>
                        <td>{u.mobile || u.email || '—'}</td>
                        <td>{u.provider ? <span className={`badge badge-${u.provider}`}>{u.provider}</span> : '—'}</td>
                        <td>{u.created_at ? new Date(u.created_at).toLocaleDateString('en-IN') : '—'}</td>
                        <td>
                          <span className={`badge ${isActive ? 'badge-active' : 'badge-disabled'}`}>
                            {st.charAt(0).toUpperCase() + st.slice(1)}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => navigate(`/users/${encodeURIComponent(u.id)}`)}
                          >
                            View Details →
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {totalPages > 1 && (
            <div className="drill-dialog-footer">
              <button type="button" className="btn-secondary btn-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>← Prev</button>
              <span className="drill-page-info">Page {page} of {totalPages}</span>
              <button type="button" className="btn-secondary btn-sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next →</button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
