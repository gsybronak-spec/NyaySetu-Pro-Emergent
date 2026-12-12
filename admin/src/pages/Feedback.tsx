import React, { useCallback, useEffect, useState } from 'react'
import { adminApi } from '../lib/api'

interface FeedbackItem {
  id: string;
  user_id: string;
  user_name?: string;
  user_mobile?: string;
  user_email?: string;
  category?: string;
  subject?: string;
  message: string;
  status: 'open' | 'replied' | string;
  admin_reply?: string | null;
  replied_at?: string | null;
  replied_by_name?: string | null;
  created_at?: string;
  user?: {
    name?: string | null;
    mobile?: string | null;
    email?: string | null;
  };
}

function fmtDateTime(iso?: string | null) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso.slice(0, 16);
  return d.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function Feedback() {
  const [items, setItems] = useState<FeedbackItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<'all' | 'open' | 'replied'>('all');
  const [monthFilter, setMonthFilter] = useState<string>('all');
  const [availableMonths, setAvailableMonths] = useState<string[]>([]);
  const [searchInput, setSearchInput] = useState('');
  const [q, setQ] = useState('');
  const [counts, setCounts] = useState({ total: 0, open: 0, replied: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [replyingId, setReplyingId] = useState<string | null>(null);
  const [replyText, setReplyText] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [actionMsg, setActionMsg] = useState('');
  const [actionErr, setActionErr] = useState('');

  useEffect(() => {
    adminApi.dashboardStats()
      .then((res) => {
        if (Array.isArray(res?.available_months)) {
          setAvailableMonths(res.available_months);
        }
      })
      .catch(() => {});
  }, []);

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    adminApi.listFeedback({
      status: statusFilter,
      month: monthFilter !== 'all' ? monthFilter : undefined,
      q: q || undefined,
      limit: 100,
    })
      .then((res) => {
        setItems(res.items || res.feedbacks || []);
        setCounts({
          total: res.total_all ?? res.total ?? 0,
          open: res.open_count ?? 0,
          replied: res.replied_count ?? 0,
        });
      })
      .catch((err) => setError(err.message || 'Failed to load feedback'))
      .finally(() => setLoading(false));
  }, [statusFilter, monthFilter, q]);

  useEffect(() => {
    load();
  }, [load]);

  const startReply = (fb: FeedbackItem) => {
    setActionErr('');
    setActionMsg('');
    setReplyingId(fb.id);
    setReplyText(fb.admin_reply || '');
  };

  const cancelReply = () => {
    setReplyingId(null);
    setReplyText('');
    setActionErr('');
  };

  const submitReply = async (fbId: string) => {
    const clean = replyText.trim();
    if (!clean) {
      setActionErr('Please enter a response before sending.');
      return;
    }
    setSubmitting(true);
    setActionErr('');
    setActionMsg('');
    try {
      const res = await adminApi.replyFeedback(fbId, clean);
      const updated = res.feedback;
      setItems((prev) => prev.map((x) => (x.id === fbId ? { ...x, ...updated } : x)));
      setReplyingId(null);
      setReplyText('');
      setActionMsg('Reply sent! It is now visible in the user’s app Notifications.');
      load();
    } catch (err: any) {
      setActionErr(err.message || 'Failed to send reply.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setQ(searchInput.trim());
  };

  return (
    <div className="dashboard">
      <div className="dashboard-header">
        <div>
          <h1>User Feedback</h1>
          <p className="dashboard-desc">
            Private feedback submitted by advocates. Your reply is delivered straight into that user’s app Notifications.
          </p>
        </div>
      </div>

      <div className="feedback-toolbar">
        <div className="feedback-tabs" role="tablist" aria-label="Filter feedback status">
          {([
            ['all', `All (${counts.total})`],
            ['open', `Pending (${counts.open})`],
            ['replied', `Replied (${counts.replied})`],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={statusFilter === key}
              className={`tab-pill ${statusFilter === key ? 'active' : ''}`}
              onClick={() => setStatusFilter(key)}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="feedback-controls">
          <select
            aria-label="Filter feedback by month"
            className="period-select"
            value={monthFilter}
            onChange={(e) => setMonthFilter(e.target.value)}
          >
            <option value="all">All Months</option>
            {availableMonths.map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>

          <form className="users-search feedback-search-form" onSubmit={handleSearchSubmit}>
            <input
              type="search"
              placeholder="Search user, mobile, message..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              aria-label="Search feedback"
            />
            <button type="submit">Search</button>
            {q && (
              <button
                type="button"
                className="btn-ghost"
                onClick={() => { setSearchInput(''); setQ(''); }}
              >
                Clear
              </button>
            )}
          </form>
        </div>
      </div>

      {actionMsg && <div className="feedback-alert success">{actionMsg}</div>}
      {error && <div className="feedback-alert error">{error}</div>}

      {loading ? (
        <div className="dashboard-loading">
          <div className="spinner"></div>
          <p>Loading feedback...</p>
        </div>
      ) : items.length === 0 ? (
        <div className="dashboard-table-card">
          <p className="no-data">No feedback entries match the current filter.</p>
        </div>
      ) : (
        <div className="feedback-list">
          {items.map((fb) => {
            const ownerName = fb.user?.name || fb.user_name || 'Advocate User';
            const ownerMobile = fb.user?.mobile || fb.user_mobile || '';
            const ownerEmail = fb.user?.email || fb.user_email || '';
            const isReplied = fb.status === 'replied' || Boolean(fb.admin_reply);
            const isEditing = replyingId === fb.id;

            return (
              <article key={fb.id} className={`feedback-card ${isReplied ? 'is-replied' : 'is-open'}`}>
                <div className="feedback-card-top">
                  <div className="feedback-user-meta">
                    <strong>{ownerName}</strong>
                    <span className="feedback-user-contact">
                      {ownerMobile ? `+91 ${ownerMobile}` : ''}
                      {ownerMobile && ownerEmail ? ' · ' : ''}
                      {ownerEmail}
                    </span>
                  </div>
                  <div className="feedback-badges">
                    <span className="category-pill">{fb.category || 'general'}</span>
                    <span className={`badge-status ${isReplied ? 'badge-published' : 'badge-draft'}`}>
                      {isReplied ? 'Replied' : 'Pending'}
                    </span>
                  </div>
                </div>

                {fb.subject && <h3 className="feedback-subject">{fb.subject}</h3>}
                <p className="feedback-body">{fb.message}</p>

                <div className="feedback-meta-row">
                  <span>Received: {fmtDateTime(fb.created_at)}</span>
                  <span>ID: <code>{fb.id}</code></span>
                </div>

                {fb.admin_reply && !isEditing && (
                  <div className="feedback-reply-box">
                    <div className="feedback-reply-head">
                      <strong>Your Reply ({fb.replied_by_name || 'Admin'})</strong>
                      <span>{fmtDateTime(fb.replied_at)}</span>
                    </div>
                    <p>{fb.admin_reply}</p>
                  </div>
                )}

                {isEditing ? (
                  <div className="feedback-composer">
                    <label htmlFor={`reply-input-${fb.id}`} className="form-label">
                      Response to Advocate (delivered to Notifications)
                    </label>
                    <textarea
                      id={`reply-input-${fb.id}`}
                      className="form-input feedback-textarea"
                      rows={4}
                      maxLength={3000}
                      placeholder="Write a clear, helpful response for the user..."
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      autoFocus
                    />
                    {actionErr && <p className="form-error">{actionErr}</p>}
                    <div className="feedback-composer-actions">
                      <button
                        type="button"
                        className="btn-secondary"
                        disabled={submitting}
                        onClick={cancelReply}
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        className="btn-primary"
                        disabled={submitting}
                        onClick={() => submitReply(fb.id)}
                      >
                        {submitting ? 'Sending...' : 'Send Reply & Notify User'}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="feedback-card-actions">
                    <button
                      type="button"
                      className={isReplied ? 'btn-secondary btn-sm' : 'btn-primary btn-sm'}
                      onClick={() => startReply(fb)}
                    >
                      {isReplied ? 'Edit / Update Reply' : 'Answer Feedback'}
                    </button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
