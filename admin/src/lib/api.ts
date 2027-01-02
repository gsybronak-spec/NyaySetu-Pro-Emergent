const BASE = import.meta.env.VITE_API_BASE || 'https://backend-gold-iota-nyngopebeg.vercel.app';

let isRefreshing = false;
let refreshSubscribers: Array<(token: string | null, error?: Error) => void> = [];

function subscribeTokenRefresh(cb: (token: string | null, error?: Error) => void) {
  refreshSubscribers.push(cb);
}

function onRefreshed(token: string | null, error?: Error) {
  refreshSubscribers.forEach((cb) => cb(token, error));
  refreshSubscribers = [];
}

async function performSilentRefresh(): Promise<string> {
  const refreshToken = localStorage.getItem('admin_refresh_token');
  if (!refreshToken) {
    throw new Error('No refresh token available');
  }

  let res: Response;
  try {
    res = await fetch(`${BASE}/api/admin/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
  } catch (err: any) {
    // Network/infrastructure failure — NOT an auth revocation.
    // Do NOT wipe credentials on network error.
    throw new Error('Network failure during session refresh');
  }

  const text = await res.text();
  let json: any = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = { raw: text };
  }

  if (!res.ok) {
    // If the refresh endpoint explicitly rejected with 401, the persistent session is revoked/expired
    if (res.status === 401) {
      localStorage.removeItem('admin_token');
      localStorage.removeItem('admin_refresh_token');
      localStorage.removeItem('admin_user');
      window.dispatchEvent(new Event('admin:unauthorized'));
    }
    const msg = json?.detail || json?.message || `HTTP ${res.status}`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }

  if (json?.token) {
    localStorage.setItem('admin_token', json.token);
    if (json.refresh_token) {
      localStorage.setItem('admin_refresh_token', json.refresh_token);
    }
    if (json.admin) {
      localStorage.setItem('admin_user', JSON.stringify(json.admin));
    }
    return json.token;
  }

  throw new Error('Invalid refresh response structure');
}

async function request(path: string, method = 'GET', body?: unknown, isRetry = false): Promise<any> {
  const token = localStorage.getItem('admin_token');
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(`${BASE}/api/admin${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err: any) {
    // Network-level failure (backend unreachable / connection reset / CORS / cold start).
    // NEVER wipe credentials on network failures.
    throw new Error('Server connection failed. Check that the backend is reachable and try again.');
  }

  const text = await res.text();
  let json: any = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = { raw: text };
  }

  if (!res.ok) {
    // Handle 401 Unauthorized
    if (res.status === 401) {
      const isAuthEndpoint = path.startsWith('/auth/login') || path.startsWith('/auth/refresh');
      
      // If it's a login endpoint or already retried once, do NOT attempt silent refresh
      if (isAuthEndpoint || isRetry) {
        if (path.startsWith('/auth/refresh')) {
          localStorage.removeItem('admin_token');
          localStorage.removeItem('admin_refresh_token');
          localStorage.removeItem('admin_user');
          window.dispatchEvent(new Event('admin:unauthorized'));
        }
        const msg = json?.detail || json?.message || `HTTP ${res.status}`;
        throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
      }

      // If a refresh is already in flight, queue this request
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          subscribeTokenRefresh((newToken, refreshErr) => {
            if (refreshErr || !newToken) {
              reject(refreshErr || new Error('Session expired. Please log in again.'));
            } else {
              resolve(request(path, method, body, true));
            }
          });
        });
      }

      // Check if we have a refresh token
      const refreshToken = localStorage.getItem('admin_refresh_token');
      if (!refreshToken) {
        localStorage.removeItem('admin_token');
        localStorage.removeItem('admin_user');
        window.dispatchEvent(new Event('admin:unauthorized'));
        throw new Error('Session expired. Please log in again.');
      }

      // Initiate single silent refresh
      isRefreshing = true;
      try {
        const newToken = await performSilentRefresh();
        isRefreshing = false;
        onRefreshed(newToken);
        return request(path, method, body, true);
      } catch (refreshErr: any) {
        isRefreshing = false;
        onRefreshed(null, refreshErr);
        throw refreshErr;
      }
    }

    // For ALL other HTTP statuses (400, 403, 404, 409, 422, 429, 500, 502, 503):
    // NEVER wipe credentials or trigger logout.
    const msg = json?.detail || json?.message || `HTTP ${res.status}`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }

  return json;
}

export const notifyAdminMutation = (type: string, payload?: any) => {
  try {
    if (typeof window !== 'undefined') {
      (window as any).notifyAdminMutation = notifyAdminMutation;
      if ('BroadcastChannel' in window) {
        const channel = new BroadcastChannel('nyaysetu_sync_channel');
        channel.postMessage({ type, payload, timestamp: Date.now() });
        channel.close();
      }
      if (window.localStorage) {
        window.localStorage.setItem('nyaysetu_sync_channel', JSON.stringify({ type, payload, timestamp: Date.now() }));
      }
    }
  } catch (e) {
    console.warn('[sync] broadcast failed', e);
  }
};

export const adminApi = {
  login: (email: string, password: string) =>
    request('/auth/login', 'POST', { email, password }),
  me: () => request('/auth/me'),
  refresh: (refreshToken?: string) =>
    request('/auth/refresh', 'POST', { refresh_token: refreshToken || localStorage.getItem('admin_refresh_token') }),
  logout: (refreshToken?: string) =>
    request('/auth/logout', 'POST', { refresh_token: refreshToken || localStorage.getItem('admin_refresh_token') }),
  dashboardStats: (month?: string) => {
    const qs = month && month !== 'all' ? `?month=${encodeURIComponent(month)}` : '';
    return request(`/dashboard/stats${qs}`);
  },
  dashboardDetails: (params: { metric: string; month?: string; q?: string; limit?: number; offset?: number }) => {
    const p = new URLSearchParams();
    p.append('metric', params.metric);
    if (params.month && params.month !== 'all') p.append('month', params.month);
    if (params.q) p.append('q', params.q);
    p.append('limit', String(params.limit ?? 50));
    p.append('offset', String(params.offset ?? 0));
    return request(`/dashboard/details?${p.toString()}`);
  },
  listPayments: (params?: { month?: string; q?: string; limit?: number; offset?: number }) => {
    const p = new URLSearchParams();
    if (params?.month && params.month !== 'all') p.append('month', params.month);
    if (params?.q) p.append('q', params.q);
    p.append('limit', String(params?.limit ?? 50));
    p.append('offset', String(params?.offset ?? 0));
    return request(`/payments?${p.toString()}`);
  },
  listFeedback: (params?: { status?: string; category?: string; month?: string; q?: string; limit?: number; offset?: number }) => {
    const p = new URLSearchParams();
    if (params?.status) p.append('status', params.status);
    if (params?.category) p.append('category', params.category);
    if (params?.month && params.month !== 'all') p.append('month', params.month);
    if (params?.q) p.append('q', params.q);
    p.append('limit', String(params?.limit ?? 50));
    p.append('offset', String(params?.offset ?? 0));
    return request(`/feedback?${p.toString()}`);
  },
  replyFeedback: (id: string, reply: string) =>
    request(`/feedback/${encodeURIComponent(id)}/reply`, 'POST', { reply }),
  adminListTemplates: (status?: string, category?: string, q?: string) => {
    const params = new URLSearchParams();
    if (status) params.append('status', status);
    if (category) params.append('category', category);
    if (q) params.append('q', q);
    const qs = params.toString();
    return request(`/templates${qs ? '?' + qs : ''}`);
  },
  adminGetTemplate: (id: string) => request(`/templates/${id}`),
  adminCreateTemplate: async (data: any) => {
    const res = await request('/templates', 'POST', data);
    notifyAdminMutation('templates_updated');
    return res;
  },
  adminUpdateTemplate: async (id: string, data: any) => {
    const res = await request(`/templates/${id}`, 'PUT', data);
    notifyAdminMutation('templates_updated');
    return res;
  },
  adminPublishTemplate: async (id: string) => {
    const res = await request(`/templates/${id}/publish`, 'POST');
    notifyAdminMutation('templates_updated');
    return res;
  },
  adminArchiveTemplate: async (id: string) => {
    const res = await request(`/templates/${id}/archive`, 'POST');
    notifyAdminMutation('templates_updated');
    return res;
  },
  adminDeleteTemplate: async (id: string) => {
    const res = await request(`/templates/${id}`, 'DELETE');
    notifyAdminMutation('templates_updated');
    return res;
  },
  adminRemoveShadowDraft: async (id: string, confirm = true) => {
    const res = await request(`/templates/${id}/draft?confirm=${confirm}`, 'DELETE');
    notifyAdminMutation('templates_updated');
    return res;
  },
  adminCloneTemplate: async (id: string, data?: any) => {
    const res = await request(`/templates/${id}/clone`, 'POST', data);
    notifyAdminMutation('templates_updated');
    return res;
  },
  adminTemplateVersions: (id: string) => request(`/templates/${id}/versions`),
  adminPreviewTemplate: (id: string, data?: any) => request(`/templates/${id}/preview`, 'POST', data),
  adminMigrateSeed: () => request('/templates/migrate-seed', 'POST'),
  adminImportAnalyze: (file_name: string, content_base64: string) =>
    request('/templates/import-word/analyze', 'POST', { file_name, content_base64 }),
  adminImportCreate: (data: any) => request('/templates/import-word', 'POST', data),
  getCaseForms: () => request('/case-forms').catch(() => fetch(`${BASE}/api/catalog/case-forms`).then(r => r.json())),
  getCaseFormConfig: (id: string) => request(`/case-forms/${id}`).catch(() => fetch(`${BASE}/api/catalog/case-forms/${id}`).then(r => r.json())),
  getCaseTypes: () => fetch(`${BASE}/api/catalog/case-types`).then(r => r.json()),
  adminSaveCaseForm: (id: string, data: any) => request(`/case-forms/${id}`, 'POST', data),
  listUsers: (paramsOrQuery?: string | { q?: string; status?: string; provider?: string; role?: string; month?: string; limit?: number; offset?: number; page?: number; page_size?: number }, limit = 50, offset = 0, month?: string) => {
    const params = new URLSearchParams();
    if (typeof paramsOrQuery === 'object' && paramsOrQuery !== null) {
      if (paramsOrQuery.q) params.append('q', paramsOrQuery.q);
      if (paramsOrQuery.status && paramsOrQuery.status !== 'all') params.append('status', paramsOrQuery.status);
      if (paramsOrQuery.provider && paramsOrQuery.provider !== 'all') params.append('provider', paramsOrQuery.provider);
      if (paramsOrQuery.role && paramsOrQuery.role !== 'all') params.append('role', paramsOrQuery.role);
      if (paramsOrQuery.month && paramsOrQuery.month !== 'all') params.append('month', paramsOrQuery.month);
      if (paramsOrQuery.page !== undefined) params.append('page', String(paramsOrQuery.page));
      if (paramsOrQuery.page_size !== undefined) params.append('page_size', String(paramsOrQuery.page_size));
      if (paramsOrQuery.limit !== undefined) params.append('limit', String(paramsOrQuery.limit));
      if (paramsOrQuery.offset !== undefined) params.append('offset', String(paramsOrQuery.offset));
    } else {
      if (paramsOrQuery) params.append('q', paramsOrQuery);
      if (month && month !== 'all') params.append('month', month);
      params.append('limit', String(limit));
      params.append('offset', String(offset));
    }
    return request(`/users?${params.toString()}`);
  },
  getUser: (id: string) => request(`/users/${encodeURIComponent(id)}`),
  updateUser: (id: string, data: Record<string, unknown>) =>
    request(`/users/${encodeURIComponent(id)}`, 'PUT', data),
  suspendUser: (id: string, reason?: string) =>
    request(`/users/${encodeURIComponent(id)}/suspend`, 'POST', { reason: reason || undefined }),
  activateUser: (id: string, reason?: string) =>
    request(`/users/${encodeURIComponent(id)}/activate`, 'POST', { reason: reason || undefined }),
  banUser: (id: string, reason?: string) =>
    request(`/users/${encodeURIComponent(id)}/ban`, 'POST', { reason: reason || undefined }),
  setUserStatus: (id: string, active: boolean, reason?: string) =>
    request(`/users/${encodeURIComponent(id)}/status`, 'PATCH', { active, reason: reason || undefined }),
  getUserWallet: (id: string) => request(`/users/${encodeURIComponent(id)}/wallet`),
  getUserWalletTransactions: (id: string, params?: { page?: number; page_size?: number; type?: string; credit_debit?: string; start_date?: string; end_date?: string }) => {
    const p = new URLSearchParams();
    if (params?.page) p.append('page', String(params.page));
    if (params?.page_size) p.append('page_size', String(params.page_size));
    if (params?.type && params.type !== 'all') p.append('type', params.type);
    if (params?.credit_debit && params.credit_debit !== 'all') p.append('credit_debit', params.credit_debit);
    if (params?.start_date) p.append('start_date', params.start_date);
    if (params?.end_date) p.append('end_date', params.end_date);
    return request(`/users/${encodeURIComponent(id)}/wallet/transactions?${p.toString()}`);
  },
  adjustUserWallet: (id: string, data: { amount: number; reason: string; reference?: string }) =>
    request(`/users/${encodeURIComponent(id)}/wallet/adjust`, 'POST', data),
  getUserPayments: (id: string, params?: { page?: number; page_size?: number; status?: string; start_date?: string; end_date?: string }) => {
    const p = new URLSearchParams();
    if (params?.page) p.append('page', String(params.page));
    if (params?.page_size) p.append('page_size', String(params.page_size));
    if (params?.status && params.status !== 'all') p.append('status', params.status);
    if (params?.start_date) p.append('start_date', params.start_date);
    if (params?.end_date) p.append('end_date', params.end_date);
    return request(`/users/${encodeURIComponent(id)}/payments?${p.toString()}`);
  },
  getUserTemplates: (id: string) => request(`/users/${encodeURIComponent(id)}/templates`),
  getUserFeedback: (id: string) => request(`/users/${encodeURIComponent(id)}/feedback`),
  getUserActivity: (id: string, params?: { page?: number; page_size?: number; start_date?: string; end_date?: string }) => {
    const p = new URLSearchParams();
    if (params?.page) p.append('page', String(params.page));
    if (params?.page_size) p.append('page_size', String(params.page_size));
    if (params?.start_date) p.append('start_date', params.start_date);
    if (params?.end_date) p.append('end_date', params.end_date);
    return request(`/users/${encodeURIComponent(id)}/activity?${p.toString()}`);
  },
  listApplications: (params?: { user_id?: string; template_id?: string; format?: string; language?: string; q?: string; start_date?: string; end_date?: string; page?: number; page_size?: number }) => {
    const p = new URLSearchParams();
    if (params?.user_id) p.append('user_id', params.user_id);
    if (params?.template_id) p.append('template_id', params.template_id);
    if (params?.format && params.format !== 'all') p.append('format', params.format);
    if (params?.language && params.language !== 'all') p.append('language', params.language);
    if (params?.q) p.append('q', params.q);
    if (params?.start_date) p.append('start_date', params.start_date);
    if (params?.end_date) p.append('end_date', params.end_date);
    if (params?.page) p.append('page', String(params.page));
    if (params?.page_size) p.append('page_size', String(params.page_size));
    return request(`/applications?${p.toString()}`);
  },
  listAuditLogs: (params?: { action?: string; admin_id?: string; entity_type?: string; entity_id?: string; q?: string; start_date?: string; end_date?: string; limit?: number; offset?: number }) => {
    const p = new URLSearchParams();
    if (params?.action) p.append('action', params.action);
    if (params?.admin_id) p.append('admin_id', params.admin_id);
    if (params?.entity_type) p.append('entity_type', params.entity_type);
    if (params?.entity_id) p.append('entity_id', params.entity_id);
    if (params?.q) p.append('q', params.q);
    if (params?.start_date) p.append('start_date', params.start_date);
    if (params?.end_date) p.append('end_date', params.end_date);
    p.append('limit', String(params?.limit ?? 50));
    p.append('offset', String(params?.offset ?? 0));
    return request(`/audit-logs?${p.toString()}`);
  },
  listCases: (params?: {
    q?: string;
    status?: string;
    category?: string;
    user_id?: string;
    page?: number;
    page_size?: number;
    limit?: number;
    offset?: number;
  }) => {
    const p = new URLSearchParams();
    if (params?.q) p.append('q', params.q);
    if (params?.status) p.append('status', params.status);
    if (params?.category) p.append('category', params.category);
    if (params?.user_id) p.append('user_id', params.user_id);
    if (params?.page !== undefined) p.append('page', String(params.page));
    if (params?.page_size !== undefined) p.append('page_size', String(params.page_size));
    if (params?.limit !== undefined) p.append('limit', String(params.limit));
    if (params?.offset !== undefined) p.append('offset', String(params.offset));
    else if (params?.page === undefined && params?.limit === undefined) {
      p.append('limit', '50');
      p.append('offset', '0');
    }
    return request(`/cases?${p.toString()}`);
  },
  getCase: (id: string) => request(`/cases/${id}`),
  deleteCase: (id: string) => request(`/cases/${id}`, 'DELETE'),
  cascadeDeleteCase: (id: string) => request(`/cases/${id}/cascade`, 'DELETE'),
  archiveCase: (id: string) => request(`/cases/${id}/archive`, 'POST'),
  restoreCase: (id: string) => request(`/cases/${id}/restore`, 'POST'),
  bulkArchiveCases: (ids: string[]) => request('/cases/bulk-archive', 'POST', { ids }),
  bulkRestoreCases: (ids: string[]) => request('/cases/bulk-restore', 'POST', { ids }),
  bulkDeleteCases: (ids: string[]) => request('/cases/bulk-delete', 'POST', { ids }),
  bulkCascadeDeleteCases: (ids: string[]) => request('/cases/bulk-cascade-delete', 'POST', { ids }),
  resetAllTestCases: (confirmText: string) => request('/cases/reset-all-test-data', 'POST', { confirm_text: confirmText }),
  listPlans: () => request('/plans'),
  createPlan: (data: any) => request('/plans', 'POST', data),
  updatePlan: (id: string, data: any) => request(`/plans/${id}`, 'PUT', data),
  setPlanStatus: (id: string, active: boolean) => request(`/plans/${id}/status`, 'POST', { active }),
  listCatalog: (kind: string) => request(`/catalog/${kind}`),
  createCatalogItem: (kind: string, data: any) => request(`/catalog/${kind}`, 'POST', data),
  updateCatalogItem: (kind: string, id: string, data: any) => request(`/catalog/${kind}/${id}`, 'PUT', data),
  deleteCatalogItem: (kind: string, id: string, hard = false) => request(`/catalog/${kind}/${id}?hard=${hard}`, 'DELETE'),
  bulkDeleteCatalogItems: (kind: string, ids: string[]) => request(`/catalog/${kind}/bulk-delete`, 'POST', { ids }),
  setCatalogStatus: (kind: string, id: string, active: boolean) => request(`/catalog/${kind}/${id}/status`, 'POST', { active }),
  reorderCatalog: (kind: string, order: string[]) => request(`/catalog/${kind}/reorder`, 'PUT', { order }),
  listSettings: () => request('/settings'),
  updateSetting: (key: string, value: number | string) => request(`/settings/${key}`, 'PUT', { value }),
  getTemplateOrder: () => request('/template-order'),
  updateTemplateOrder: async (order: string[]) => {
    const res = await request('/template-order', 'PUT', { template_order: order });
    notifyAdminMutation('templates_updated', { order });
    return res;
  },
  reorderTemplates: async (order: string[]) => {
    const res = await request('/template-order', 'PUT', { template_order: order });
    notifyAdminMutation('templates_updated', { order });
    return res;
  },
  bulkDeleteTemplates: async (ids: string[]) => {
    const res = await request('/templates/bulk-delete', 'POST', { ids });
    notifyAdminMutation('templates_updated', { ids });
    return res;
  },
};
