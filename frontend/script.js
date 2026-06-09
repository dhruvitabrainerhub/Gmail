// State management
const state = {
    userId: null,
    userEmail: null,
    username: null,
    jwtToken: null,
    gmailLinked: false,
    gmailEmail: null,
    currentPage: 1,
    pageLimit: 50,
    currentFolder: 'inbox',
    emails: [],
    totalEmails: 0,
    hasMore: true,
    isLoadingEmails: false,
    filters: {
        sender: '',
        search: ''
    }
};

// API Configuration
const API_BASE = 'http://localhost:8000';

// DOM Elements
const loginView = document.getElementById('login-view');
const gmailConnectView = document.getElementById('gmail-connect-view');
const mainView = document.getElementById('main-view');
const loginForm = document.getElementById('login-form');
const registerForm = document.getElementById('register-form');
const gmailConnectForm = document.getElementById('gmail-connect-form');
const tabLogin = document.getElementById('tab-login');
const tabRegister = document.getElementById('tab-register');
const authError = document.getElementById('auth-error');
const gmailConnectError = document.getElementById('gmail-connect-error');
const gmailConnectLogoutBtn = document.getElementById('gmail-connect-logout');
const logoutBtn = document.getElementById('logout-btn');
const syncBtn = document.getElementById('sync-btn');
const syncStatus = document.getElementById('sync-status');
const emailList = document.getElementById('email-list');
const loading = document.getElementById('loading');
const userEmail = document.getElementById('user-email');
const emailModal = document.getElementById('email-modal');
const emailDetail = document.getElementById('email-detail');
const modalClose = document.querySelector('.modal-close');
const searchFilter = document.getElementById('search-filter');
const pageInfo = document.getElementById('page-info');
const emailListContainer = document.getElementById('email-list-container');
const scrollLoader = document.getElementById('scroll-loader');
const menuBtn = document.getElementById('menu-btn');
const gmailBody = document.getElementById('gmail-body');

const profileMenu = document.querySelector('.profile-menu');
const profileDropdown = document.getElementById('profile-dropdown');
const userEmailAvatar = document.getElementById('user-email-avatar');
const selectAllCheckbox = document.getElementById('select-all');
const composeBtn = document.getElementById('compose-btn');
const composeModal = document.getElementById('compose-modal');
const composeForm = document.getElementById('compose-form');
const navItems = document.querySelectorAll('.nav-item[data-folder]');

// Event Listeners
loginForm?.addEventListener('submit', handleLoginSubmit);
registerForm?.addEventListener('submit', handleRegisterSubmit);
tabLogin?.addEventListener('click', () => switchAuthTab('login'));
tabRegister?.addEventListener('click', () => switchAuthTab('register'));
gmailConnectForm?.addEventListener('submit', handleGmailConnectSubmit);
gmailConnectLogoutBtn?.addEventListener('click', handleLogout);
logoutBtn.addEventListener('click', handleLogout);
syncBtn.addEventListener('click', handleSync);
modalClose.addEventListener('click', closeModal);
document.querySelector('.modal-overlay')?.addEventListener('click', closeModal);

menuBtn?.addEventListener('click', () => {
    gmailBody?.classList.toggle('sidebar-collapsed');
});

searchFilter.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        state.filters.search = searchFilter.value.trim();
        resetEmailList();
        loadEmails();
    }
});

emailListContainer?.addEventListener('scroll', () => {
    if (!state.hasMore || state.isLoadingEmails) return;
    const { scrollTop, scrollHeight, clientHeight } = emailListContainer;
    if (scrollTop + clientHeight >= scrollHeight - 120) {
        loadEmails({ append: true });
    }
});

profileMenu.addEventListener('click', (e) => {
    if (e.target.closest('.avatar')) {
        profileDropdown.classList.toggle('hidden');
    }
});

document.addEventListener('click', (e) => {
    if (!profileMenu.contains(e.target)) {
        profileDropdown.classList.add('hidden');
    }
});

navItems.forEach(item => {
    item.addEventListener('click', () => {
        const folder = item.dataset.folder;
        if (!folder) return;
        state.currentFolder = folder;
        resetEmailList();
        navItems.forEach(n => n.classList.remove('active'));
        item.classList.add('active');
        loadEmails();
    });
});

composeBtn?.addEventListener('click', openCompose);
composeForm?.addEventListener('submit', handleSendEmail);
document.querySelectorAll('.compose-close, .compose-overlay').forEach(el => {
    el.addEventListener('click', closeCompose);
});

// Initialize — always start at register/login; inbox only after Gmail linked
document.addEventListener('DOMContentLoaded', () => {
    resetModals();
    handleOAuthReturnParams();
    showLoginView();
    validateStoredSession();
});

function handleOAuthReturnParams() {
    const params = new URLSearchParams(window.location.search);
    const gmailError = params.get('gmail_error');
    const gmailLinked = params.get('gmail_linked');

    if (gmailError || gmailLinked) {
        window.history.replaceState({}, document.title, window.location.pathname);
    }

    if (gmailLinked === '1') {
        sessionStorage.setItem('justLinkedGmail', '1');
        state.gmailLinked = true;
        localStorage.setItem('gmailLinked', '1');
    }

    if (gmailError) {
        sessionStorage.setItem('gmailOAuthError', gmailError);
    }
}

function resetModals() {
    emailModal?.classList.add('hidden');
    composeModal?.classList.add('hidden');
    if (emailDetail) emailDetail.innerHTML = '';
    loading?.classList.add('hidden');
}

function applyAuthResponse(data) {
    state.userId = data.user_id;
    state.userEmail = data.email;
    state.username = data.username || '';
    state.jwtToken = data.access_token;
    state.gmailLinked = !!data.gmail_linked;
    state.gmailEmail = data.gmail_email || null;

    localStorage.setItem('userId', state.userId);
    localStorage.setItem('userEmail', state.userEmail);
    localStorage.setItem('jwtToken', state.jwtToken);
    localStorage.setItem('username', state.username);
    localStorage.setItem('gmailLinked', state.gmailLinked ? '1' : '0');
    if (state.gmailEmail) {
        localStorage.setItem('gmailEmail', state.gmailEmail);
    }
}

function clearSession() {
    localStorage.removeItem('userId');
    localStorage.removeItem('userEmail');
    localStorage.removeItem('jwtToken');
    localStorage.removeItem('username');
    localStorage.removeItem('gmailLinked');
    localStorage.removeItem('gmailEmail');
    state.userId = null;
    state.userEmail = null;
    state.username = null;
    state.jwtToken = null;
    state.gmailLinked = false;
    state.gmailEmail = null;
}

async function validateStoredSession() {
    const userId = localStorage.getItem('userId');
    const jwtToken = localStorage.getItem('jwtToken');

    if (!userId || !jwtToken) return;

    state.userId = userId;
    state.userEmail = localStorage.getItem('userEmail');
    state.username = localStorage.getItem('username');
    state.jwtToken = jwtToken;
    state.gmailLinked = localStorage.getItem('gmailLinked') === '1';
    state.gmailEmail = localStorage.getItem('gmailEmail');

    try {
        const profile = await apiCall('/auth/user');
        state.gmailLinked = !!profile.gmail_linked;
        state.gmailEmail = profile.gmail_email || state.gmailEmail;

        // Trust backend redirect after successful Connect Gmail
        if (sessionStorage.getItem('justLinkedGmail') === '1') {
            sessionStorage.removeItem('justLinkedGmail');
            if (!state.gmailLinked) {
                const status = await apiCall('/auth/gmail/status');
                state.gmailLinked = !!status.gmail_linked;
                state.gmailEmail = status.gmail_email || state.gmailEmail;
            }
            if (state.gmailLinked) {
                localStorage.setItem('gmailLinked', '1');
                if (state.gmailEmail) localStorage.setItem('gmailEmail', state.gmailEmail);
            }
        }

        localStorage.setItem('gmailLinked', state.gmailLinked ? '1' : '0');

        const oauthError = sessionStorage.getItem('gmailOAuthError');
        if (oauthError) {
            sessionStorage.removeItem('gmailOAuthError');
            showAuthError(oauthError);
            showLoginView();
            return;
        }

        routeAfterAuth();
    } catch {
        clearSession();
        showLoginView();
    }
}

function hideAllViews() {
    loginView?.classList.add('hidden');
    gmailConnectView?.classList.add('hidden');
    mainView?.classList.add('hidden');
}

function routeAfterAuth() {
    if (!state.jwtToken) {
        showLoginView();
        return;
    }
    if (state.gmailLinked) {
        showMainView();
    } else {
        showGmailConnectView();
    }
}

function switchAuthTab(tab) {
    authError?.classList.add('hidden');
    if (tab === 'register') {
        loginForm?.classList.add('hidden');
        registerForm?.classList.remove('hidden');
        tabLogin?.classList.remove('active');
        tabRegister?.classList.add('active');
    } else {
        registerForm?.classList.add('hidden');
        loginForm?.classList.remove('hidden');
        tabRegister?.classList.remove('active');
        tabLogin?.classList.add('active');
    }
}

function showAuthError(message) {
    if (!authError) return;
    authError.textContent = message;
    authError.classList.remove('hidden');
}

async function handleLoginSubmit(e) {
    e.preventDefault();
    authError?.classList.add('hidden');
    const email = document.getElementById('login-email')?.value?.trim();
    const password = document.getElementById('login-password')?.value;
    try {
        const data = await apiCall('/auth/login', 'POST', { email, password });
        applyAuthResponse(data);
        routeAfterAuth();
    } catch (err) {
        showAuthError(err.message || 'Login failed');
    }
}

async function startGmailOAuthRedirect() {
    const data = await apiCall('/auth/gmail/connect', 'GET');
    if (!data?.url) {
        throw new Error('No Google authorization URL returned.');
    }
    window.location.href = data.url;
}

async function handleRegisterSubmit(e) {
    e.preventDefault();
    authError?.classList.add('hidden');
    const email = document.getElementById('register-email')?.value?.trim();
    const password = document.getElementById('register-password')?.value;
    const username = document.getElementById('register-username')?.value?.trim() || '';
    try {
        const data = await apiCall('/auth/register', 'POST', { email, password, username });
        applyAuthResponse(data);
        await startGmailOAuthRedirect();
    } catch (err) {
        showAuthError(err.message || 'Registration failed');
    }
}

function showGmailConnectError(message) {
    if (!gmailConnectError) return;
    gmailConnectError.textContent = message;
    gmailConnectError.classList.remove('hidden');
}

async function handleGmailConnectSubmit(e) {
    e.preventDefault();
    gmailConnectError?.classList.add('hidden');
    const access_token = document.getElementById('gmail-access-token')?.value?.trim();
    const refresh_token = document.getElementById('gmail-refresh-token')?.value?.trim() || '';
    const gmail_email = document.getElementById('gmail-email-optional')?.value?.trim() || '';
    if (!access_token) {
        showGmailConnectError('access_token is required.');
        return;
    }
    try {
        const data = await apiCall('/auth/gmail/connect', 'POST', {
            access_token,
            refresh_token,
            gmail_email,
        });
        state.gmailLinked = true;
        state.gmailEmail = data.gmail_email || state.gmailEmail;
        localStorage.setItem('gmailLinked', '1');
        if (state.gmailEmail) localStorage.setItem('gmailEmail', state.gmailEmail);
        showMainView();
    } catch (err) {
        showGmailConnectError(err.message || 'Failed to connect Gmail');
    }
}

// Helper function to make authenticated API calls
async function apiCall(endpoint, method = 'GET', body = null) {
    const options = {
        method,
        headers: {
            'Content-Type': 'application/json',
        }
    };

    if (state.jwtToken) {
        options.headers['Authorization'] = `Bearer ${state.jwtToken}`;
    }

    if (body) {
        options.body = JSON.stringify(body);
    }

    const response = await fetch(`${API_BASE}${endpoint}`, options);

    if (response.status === 401) {
        handleLogout();
        throw new Error('Session expired. Please login again.');
    }

    if (!response.ok) {
        const error = await response.json();
        const detail = error.detail;
        const msg = typeof detail === 'string' ? detail : JSON.stringify(detail);
        throw new Error(msg || 'API Error');
    }

    return response.json();
}

// Show Login View
function showLoginView() {
    resetModals();
    hideAllViews();
    loginView?.classList.remove('hidden');
    document.body.classList.remove('authenticated');
}

function showGmailConnectView() {
    resetModals();
    hideAllViews();
    gmailConnectView?.classList.remove('hidden');
    document.body.classList.remove('authenticated');
    gmailConnectError?.classList.add('hidden');
}

// Show Main View (only when Gmail is linked)
function showMainView() {
    if (!state.gmailLinked) {
        showGmailConnectView();
        return;
    }
    resetModals();
    hideAllViews();
    mainView?.classList.remove('hidden');
    document.body.classList.add('authenticated');

    const displayEmail = state.gmailEmail || state.userEmail;
    userEmail.textContent = displayEmail;
    
    if (displayEmail && displayEmail.length > 0) {
        userEmailAvatar.textContent = displayEmail.charAt(0).toUpperCase();
    }
    
    loadFolderCounts();
    loadEmails();
}

// Logout
function handleLogout() {
    clearSession();
    state.currentPage = 1;
    state.emails = [];
    showLoginView();
}

// Sync Emails
async function handleSync() {
    if (!state.userId) return;
    if (!state.gmailLinked) {
        showGmailConnectView();
        return;
    }

    try {
        syncBtn.disabled = true;
        syncStatus.textContent = 'Syncing...';
        syncStatus.className = 'status-badge status-syncing';

        const data = await apiCall(`/api/sync`, 'POST');

        syncStatus.textContent = 'Synced';
        syncStatus.style.display = 'inline-block';
        
        // Reload emails
        resetEmailList();
        await loadFolderCounts();
        await loadEmails();

        setTimeout(() => {
            syncStatus.style.display = 'none';
            syncBtn.disabled = false;
        }, 3000);
    } catch (error) {
        syncStatus.textContent = 'Failed';
        syncStatus.className = 'status-badge status-error';
        alert('Sync failed: ' + error.message);
        syncBtn.disabled = false;
    }
}

// Load exact Gmail folder counts
async function loadFolderCounts() {
    if (!state.userId) return;
    try {
        const data = await apiCall('/api/emails/counts');
        const counts = data.counts || {};
        const folders = ['inbox', 'starred', 'sent', 'drafts', 'spam', 'trash'];
        folders.forEach(folder => {
            const el = document.getElementById(`count-${folder}`);
            if (!el) return;
            const c = counts[folder] || {};
            // Inbox shows unread count like Gmail; others show total
            if (folder === 'inbox') {
                el.textContent = c.unread > 0 ? c.unread : '';
            } else {
                el.textContent = c.total > 0 ? c.total : '';
            }
        });
    } catch (error) {
        console.error('Error loading counts:', error);
    }
}

function resetEmailList() {
    state.currentPage = 1;
    state.hasMore = true;
    state.emails = [];
    state.totalEmails = 0;
    emailList.innerHTML = '';
}

function updatePageInfo() {
    const loaded = emailList.querySelectorAll('.email-row').length;
    if (state.totalEmails === 0) {
        pageInfo.textContent = '0 of 0';
    } else {
        pageInfo.textContent = `${loaded} of ${state.totalEmails}`;
    }
}

// Load Emails (infinite scroll: append on scroll)
async function loadEmails(options = {}) {
    const append = options.append === true;
    if (!state.userId || state.isLoadingEmails) return;
    if (append && !state.hasMore) return;

    try {
        state.isLoadingEmails = true;
        if (append) {
            scrollLoader?.classList.remove('hidden');
        } else {
            loading.classList.remove('hidden');
            emailList.innerHTML = '';
        }

        let endpoint = `/api/emails?page=${state.currentPage}&limit=${state.pageLimit}&folder=${state.currentFolder}`;

        if (state.filters.sender) {
            endpoint += `&sender=${encodeURIComponent(state.filters.sender)}`;
        }
        if (state.filters.search) {
            endpoint += `&q=${encodeURIComponent(state.filters.search)}`;
        }

        const data = await apiCall(endpoint);
        const batch = data.emails || [];

        state.totalEmails = data.total;
        state.hasMore = state.currentPage < data.pages;

        if (!append && batch.length === 0) {
            emailList.innerHTML = `<p class="empty-state">No emails in ${state.currentFolder}. Click the sync button above to load mail from Gmail.</p>`;
        } else {
            batch.forEach(email => {
                state.emails.push(email);
                emailList.appendChild(createEmailItem(email));
            });
        }

        if (state.hasMore) {
            state.currentPage += 1;
        }

        updatePageInfo();
        loading.classList.add('hidden');
        scrollLoader?.classList.add('hidden');
    } catch (error) {
        console.error('Error loading emails:', error);
        loading.classList.add('hidden');
        scrollLoader?.classList.add('hidden');
    } finally {
        state.isLoadingEmails = false;
    }
}

// Parse first address from a To/From header (comma-separated allowed)
function parseAddressField(raw) {
    if (!raw || typeof raw !== 'string') return { displayName: '', email: '' };
    const first = raw.split(',')[0].trim();
    const match = first.match(/^([^<]+)\s*<([^>]+)>$/);
    if (match) {
        return {
            displayName: match[1].trim().replace(/^"|"$/g, ''),
            email: match[2].trim(),
        };
    }
    if (first.includes('@')) {
        return { displayName: '', email: first };
    }
    return { displayName: first, email: '' };
}

// Gmail-style short recipient label for Sent list rows
function formatSentListRecipient(raw) {
    const { displayName, email } = parseAddressField(raw);
    if (displayName && displayName.length <= 24) {
        return displayName.length > 14 ? displayName.slice(0, 14) + '.' : displayName;
    }
    const addr = email || raw || '';
    const at = addr.indexOf('@');
    if (at === -1) return (displayName || addr || 'Unknown').slice(0, 14);
    const local = addr.slice(0, at);
    const parts = local.split('.');
    if (parts.length >= 2) {
        const second = parts[1].slice(0, 5);
        return `${parts[0]}.${second}.`;
    }
    return local.length > 12 ? local.slice(0, 12) + '.' : local;
}

function formatSenderDisplayName(sender) {
    if (!sender) return 'Unknown';
    const { displayName } = parseAddressField(sender);
    return displayName || sender.split('<')[0].trim().replace(/^"|"$/g, '') || sender;
}

function getRowPartyLabel(email) {
    if (state.currentFolder === 'sent') {
        const toRaw = email.to || '';
        const short = formatSentListRecipient(toRaw);
        return toRaw ? `To: ${short}` : 'To: (unknown)';
    }
    return formatSenderDisplayName(email.sender);
}

function getRowPartyTooltip(email) {
    if (state.currentFolder === 'sent') {
        return email.to || 'Re-sync to load recipient';
    }
    return email.sender || '';
}

function formatDetailToField(fullEmail) {
    const isSentView = state.currentFolder === 'sent' || fullEmail.is_sent;
    if (!isSentView) {
        return escapeHtml(fullEmail.to || '');
    }
    const to = (fullEmail.to || '').trim();
    if (to) return escapeHtml(to);
    return '<span class="meta-hint">Re-sync to load recipient</span>';
}

// Create Email Item
function createEmailItem(email) {
    const div = document.createElement('div');
    div.className = email.is_read ? 'email-row read' : 'email-row unread';
    
    const date = new Date(email.date.seconds * 1000 || email.date);
    
    // Format date like Gmail (e.g. "May 21" or "10:30 AM")
    const now = new Date();
    let dateStr;
    if (date.toDateString() === now.toDateString()) {
        dateStr = date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    } else {
        dateStr = date.toLocaleDateString([], { month: 'short', day: 'numeric' });
    }

    const preview = email.body?.substring(0, 100)?.replace(/\n/g, ' ') || '';
    const rowPartyLabel = getRowPartyLabel(email);
    const rowPartyTooltip = getRowPartyTooltip(email);

    const starredClass = email.is_starred ? 'starred' : '';
    const starFill = email.is_starred ? '#f4b400' : '#cfcfcf';

    div.innerHTML = `
        <div class="row-actions">
            <div class="row-checkbox" onclick="event.stopPropagation()">
                <input type="checkbox" data-email-id="${email.id}">
            </div>
            <div class="row-star ${starredClass}" onclick="event.stopPropagation()" data-id="${email.id}" data-starred="${email.is_starred}">
                <svg focusable="false" viewBox="0 0 24 24"><path fill="${starFill}" d="M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z"></path></svg>
            </div>
        </div>
        <div class="row-sender" title="${escapeHtml(rowPartyTooltip)}">${escapeHtml(rowPartyLabel)}</div>
        <div class="row-content">
            <span class="row-subject">${escapeHtml(email.subject)}</span>
            <span class="row-snippet"> - ${escapeHtml(preview)}</span>
        </div>
        <div class="row-hover-actions" onclick="event.stopPropagation()">
            <button class="icon-btn row-action-btn" title="Archive" aria-label="Archive">
                <svg focusable="false" viewBox="0 0 24 24"><path d="M20.54 5.23l-1.39-1.68C18.88 3.21 18.47 3 18 3H6c-.47 0-.88.21-1.16.55L3.46 5.23C3.17 5.57 3 6.02 3 6.5V19c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V6.5c0-.48-.17-.93-.46-1.27zM12 17.5L6.5 12H10v-2h4v2h3.5L12 17.5zM5.12 5l.81-1h12.14l.81 1H5.12z"></path></svg>
            </button>
            <button class="icon-btn row-action-btn delete-btn" title="Delete" aria-label="Delete" data-id="${email.id}">
                <svg focusable="false" viewBox="0 0 24 24"><path d="M15 4V3H9v1H4v2h1v13c0 1.1.9 2 2 2h10c1.1 0 2-.9 2-2V6h1V4h-5zm2 15H7V6h10v13zM9 8h2v9H9zm4 0h2v9h-2z"></path></svg>
            </button>
        </div>
        <div class="row-date">${dateStr}</div>
    `;

    div.querySelector('.delete-btn')?.addEventListener('click', () => trashEmail(email.id));
    div.querySelector('.row-star')?.addEventListener('click', (e) => toggleStar(email.id, email.is_starred, e.currentTarget));
    div.onclick = () => showEmailDetail(email);
    return div;
}

// Show Email Detail
async function showEmailDetail(email) {
    try {
        const fullEmail = await apiCall(`/api/emails/${email.id}`);

        const date = new Date(fullEmail.date.seconds * 1000 || fullEmail.date);

        let attachmentsHtml = '';
        if (fullEmail.attachments && fullEmail.attachments.length > 0) {
            attachmentsHtml = `
                <div class="detail-attachments">
                    <h4>Attachments (${fullEmail.attachments.length})</h4>
                    ${fullEmail.attachments.map(att => `
                        <div class="attachment-item">
                            <div class="attachment-icon">📎</div>
                            <div class="attachment-info">
                                <div class="attachment-name">${escapeHtml(att.filename)}</div>
                                <div class="attachment-size">${formatFileSize(att.size)}</div>
                            </div>
                        </div>
                    `).join('')}
                </div>
            `;
        }

        emailDetail.innerHTML = `
            <div class="detail-header">
                <div class="detail-subject">${escapeHtml(fullEmail.subject)}</div>
                <div class="detail-meta">
                    <div class="meta-row">
                        <span class="meta-label">From:</span>
                        <span>${escapeHtml(fullEmail.sender)}</span>
                    </div>
                    <div class="meta-row">
                        <span class="meta-label">To:</span>
                        <span>${formatDetailToField(fullEmail)}</span>
                    </div>
                    <div class="meta-row">
                        <span class="meta-label">Date:</span>
                        <span>${date.toLocaleString()}</span>
                    </div>
                </div>
            </div>
            <div class="detail-body" id="detail-body-container"></div>
            ${attachmentsHtml}
        `;

        renderEmailBody(fullEmail);

        emailModal.classList.remove('hidden');
    } catch (error) {
        alert('Error loading email: ' + error.message);
    }
}

// Render email body — prefer HTML (formatted) over plain text (raw URLs)
function renderEmailBody(email) {
    const container = document.getElementById('detail-body-container');
    if (!container) return;
    container.innerHTML = '';

    const html = (email.html_body || '').trim();
    const plain = (email.body || '').trim();

    if (html) {
        const frame = document.createElement('iframe');
        frame.className = 'detail-body-frame';
        frame.setAttribute('sandbox', 'allow-same-origin');
        frame.setAttribute('title', 'Email content');
        frame.srcdoc = html;
        frame.onload = () => {
            try {
                const doc = frame.contentDocument;
                if (doc && doc.body) {
                    frame.style.height = Math.min(doc.body.scrollHeight + 24, 2000) + 'px';
                }
            } catch (_) {
                frame.style.height = '480px';
            }
        };
        container.appendChild(frame);
        return;
    }

    if (plain) {
        const pre = document.createElement('div');
        pre.className = 'detail-body-text';
        pre.textContent = plain;
        container.appendChild(pre);
        return;
    }

    container.innerHTML = '<p class="empty-state">No message content.</p>';
}

// Close Modal
function closeModal() {
    emailModal.classList.add('hidden');
}

// Removed handleApplyFilters since search is now bound to Enter key on the input directly

// Move to Trash/Bin
async function trashEmail(emailId) {
    if (!confirm('Move this email to Trash?')) return;
    try {
        await apiCall(`/api/emails/${emailId}`, 'DELETE');
        resetEmailList();
        await loadFolderCounts();
        await loadEmails();
    } catch (error) {
        alert('Move to trash failed: ' + error.message);
    }
}

// Star / Unstar
async function toggleStar(emailId, isStarred, el) {
    try {
        const endpoint = isStarred ? `/api/emails/${emailId}/unstar` : `/api/emails/${emailId}/star`;
        await apiCall(endpoint, 'POST');
        resetEmailList();
        await loadFolderCounts();
        await loadEmails();
    } catch (error) {
        alert('Star action failed: ' + error.message);
    }
}

// Compose
function openCompose() {
    composeModal?.classList.remove('hidden');
}

function closeCompose() {
    composeModal?.classList.add('hidden');
    composeForm?.reset();
}

async function handleSendEmail(e) {
    e.preventDefault();
    const to = document.getElementById('compose-to').value.trim();
    const subject = document.getElementById('compose-subject').value.trim();
    const body = document.getElementById('compose-body').value.trim();
    try {
        await apiCall('/api/emails/send', 'POST', { to, subject, body });
        closeCompose();
        alert('Email sent!');
        state.currentFolder = 'sent';
        navItems.forEach(n => n.classList.toggle('active', n.dataset.folder === 'sent'));
        resetEmailList();
        await loadFolderCounts();
        await loadEmails();
    } catch (error) {
        alert('Send failed: ' + error.message);
    }
}

// Select all checkboxes
if (selectAllCheckbox) {
    selectAllCheckbox.addEventListener('change', (e) => {
        document.querySelectorAll('.row-checkbox input').forEach(cb => {
            cb.checked = e.target.checked;
        });
    });
}

// Utility Functions
function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
}
