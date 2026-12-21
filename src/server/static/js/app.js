// MirrorChat 管理台脚本

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const state = {
    tab: 'overview',
    status: null,
    contacts: { users: [], rooms: [] },
    mappings: [],
    sends: [],
    messages: [],
    search: '',
    selectedContact: null,
    selectedMapping: null,
    selectedChat: null,
    plugins: [],
    selectedPlugin: null,
    logs: [],
    logAfter: 0,
    logAutoScroll: true
};

// 工具

const esc = (value) => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');

const shortTime = (value) => {
    if (!value) return '';
    const text = String(value);
    return text.length > 16 ? text.slice(5, 16) : text;
};

const shortId = (value) => {
    if (!value) return '';
    return value.length > 18 ? `${value.slice(0, 9)}…${value.slice(-6)}` : value;
};

const initial = (name, fallback = '?') => {
    const text = String(name || fallback).trim();
    return text ? [...text][0] : fallback;
};

const typeIcon = (type) => {
    const icons = {
        text: '<svg viewBox="0 0 24 24"><path d="M4 5h16v3H4V5Zm0 5h16v3H4v-3Zm0 5h10v3H4v-3Z"/></svg>',
        image: '<svg viewBox="0 0 24 24"><path d="M4 5h16v14H4V5Zm2 2v10h12V7H6Zm2 8 2.5-3 2 2.4 1.6-1.8L17 15H8Z"/></svg>',
        video: '<svg viewBox="0 0 24 24"><path d="M4 5h12v14H4V5Zm2 2v10h8V7H6Zm10 3 4-3v10l-4-3v-4Z"/></svg>',
        file: '<svg viewBox="0 0 24 24"><path d="M6 3h8l4 4v14H6V3Zm2 2v14h8V8h-3V5H8Zm2 6h6v2h-6v-2Zm0 4h6v2h-6v-2Z"/></svg>'
    };
    return icons[type] || icons.text;
};

const typeName = (type) => {
    const map = {
        text: '文本',
        image: '图片',
        file: '文件',
        video: '视频',
        1: '文本',
        3: '图片',
        34: '语音',
        37: '好友邀请',
        42: '名片',
        43: '视频',
        47: '表情',
        48: '位置',
        49: '链接/文件',
        50: '通话',
        10000: '系统',
        10002: '系统'
    };
    return map[type] || `类型 ${type}`;
};

const statusBadge = (status) => {
    const map = {
        success: ['badge--success', '成功'],
        fail: ['badge--danger', '失败'],
        wait: ['badge--warning', '等待'],
        start: ['badge--warning', '发送中'],
        cancel: ['', '取消']
    };
    const [cls, text] = map[status] || ['', status];
    return `<span class="badge ${cls}">${esc(text)}</span>`;
};

const statName = (item, comment) => {
    const period = item.startsWith('past_day_') ? '今日'
        : item.startsWith('past_week_') ? '本周'
            : item.startsWith('past_month_') ? '本月' : '';
    const key = item.replace(/^past_(day|week|month)_/, '');
    const map = {
        receive_count: '收到消息',
        send_count: '已发送',
        user_count: '好友',
        room_count: '群聊',
        room_user_count: '群成员',
        receive_last_time: '最后接收',
        send_last_time: '最后发送'
    };
    return period + (map[key] || comment || item);
};

const accountInfo = () => state.status?.runtime?.login_info || {};

const findContact = (id) => [...state.contacts.users, ...state.contacts.rooms].find((row) => row.id === id);

const avatarHtml = (id, name, fallback = '?', cls = '') => {
    const contact = findContact(id);
    const account = accountInfo();
    const hasAvatar = contact?.avatar || (account.id === id && account.avatar);
    const content = hasAvatar
        ? `<img src="/api/avatar/${encodeURIComponent(id)}" alt="" loading="lazy">`
        : esc(initial(name, fallback));
    return `<span class="avatar ${cls}">${content}</span>`;
};

let toastTimer = null;
const toast = (text, isError = false) => {
    const node = $('#toast');
    node.textContent = text;
    node.classList.toggle('is-error', isError);
    node.classList.add('is-show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => node.classList.remove('is-show'), 3200);
};

const api = async (path, options = {}) => {
    const response = await fetch(path, {
        headers: { 'Content-Type': 'application/json' },
        ...options
    });
    let data = null;
    try {
        data = await response.json();
    } catch {
        data = null;
    }
    if (!response.ok || (data && data.ok === false)) {
        throw new Error(data?.error || `请求失败 (${response.status})`);
    }
    return data;
};

const loadData = async () => {
    const before = JSON.stringify({
        contacts: state.contacts,
        mappings: state.mappings,
        sends: state.sends,
        messages: state.messages
    });
    try {
        if (state.tab === 'contacts') {
            const query = state.search ? `?search=${encodeURIComponent(state.search)}` : '';
            state.contacts = await api(`/api/contacts${query}`);
        } else if (state.tab === 'mappings') {
            state.mappings = (await api('/api/mappings')).mappings;
        } else if (state.tab === 'sends') {
            state.sends = (await api('/api/sends?limit=80')).sends;
        } else if (state.tab === 'messages') {
            const [messages, sends, contacts] = await Promise.all([
                api('/api/messages?limit=200'),
                api('/api/sends?limit=200'),
                api('/api/contacts')
            ]);
            state.messages = messages.messages;
            state.sends = sends.sends;
            state.contacts = contacts;
            if (!state.selectedChat) {
                const first = conversationList()[0];
                if (first) selectChat(first.id);
            }
        } else if (state.tab === 'plugins') {
            state.plugins = (await api('/api/plugins')).plugins;
        } else {
            state.sends = (await api('/api/sends?limit=12')).sends;
        }
    } catch (error) {
        toast(error.message, true);
    }
    const after = JSON.stringify({
        contacts: state.contacts,
        mappings: state.mappings,
        sends: state.sends,
        messages: state.messages
    });
    return before !== after;
};

const loadStatus = async () => {
    try {
        state.status = await api('/api/status');
    } catch (error) {
        state.status = null;
    }
    renderStatus();
};

// 状态栏

const renderStatus = () => {
    const data = state.status;
    const ports = data?.ports || {};
    const dbOk = Boolean(data?.database?.ok);
    const login = data?.runtime?.login_info || {};

    const setPill = (selector, ok, text) => {
        const node = $(selector);
        node.classList.toggle('is-ok', Boolean(ok));
        node.classList.toggle('is-warn', ok === 'warn');
        node.innerHTML = `<i></i>${esc(text)}`;
    };

    setPill('#pillHook', ports.hook, 'Hook');
    setPill('#pillFlow', ports.workflow, '工作流');
    setPill('#pillDb', dbOk, '数据库');

    const dot = $('#railDot');
    dot.classList.toggle('is-ok', dbOk && ports.hook && ports.workflow);
    dot.classList.toggle('is-warn', dbOk && !(ports.hook && ports.workflow));
    dot.title = login.name ? `已登录：${login.name}` : '服务状态';

    // 当前账号头像。
    const brandImg = $('#brandImg');
    const brandIcon = $('#brandIcon');
    if (brandImg && brandIcon) {
        if (login.avatar && login.id) {
            brandImg.src = `/api/avatar/${encodeURIComponent(login.id)}`;
            brandImg.classList.remove('hidden');
            brandIcon.classList.add('hidden');
        } else {
            brandImg.classList.add('hidden');
            brandIcon.classList.remove('hidden');
        }
    }
};

// 会话

const conversationList = () => {
    const map = new Map();
    [...state.messages].forEach((message) => {
        const id = message.room_id || message.user_id || '系统';
        const item = map.get(id) || { id, count: 0, last: null };
        item.count += 1;
        if (!item.last || String(message.message_time) > String(item.last.message_time)) {
            item.last = message;
        }
        map.set(id, item);
    });
    return [...map.values()].sort((a, b) => String(b.last?.message_time || '').localeCompare(String(a.last?.message_time || '')));
};

const contactName = (id) => {
    const item = [...state.contacts.users, ...state.contacts.rooms].find((row) => row.id === id);
    return item?.name || '';
};

const selectChat = (id) => {
    state.selectedChat = id;
    state.scrollToBottom = true;
    state.scrollTarget = id;
    const target = $('#sendTarget');
    if (target) target.value = id;
};

const mergedMessages = (id) => {
    const received = state.messages
        .filter((message) => (message.room_id || message.user_id || '系统') === id)
        .map((message) => ({
            dir: 'in',
            message_id: message.message_id,
            time: message.message_time,
            type: message.type,
            text: message.data,
            parsed: message.parsed,
            who: message.user_id
        }));
    const sent = state.sends
        .filter((send) => send.receive_id === id)
        .map((send) => ({
            dir: 'out',
            send_id: send.send_id,
            time: send.create_time,
            type: send.type,
            text: send.parameter?.text || send.parameter?.file_path || '',
            status: send.status
        }));
    return [...received, ...sent].sort((a, b) => String(a.time).localeCompare(String(b.time)));
};

// 侧栏

const renderList = () => {
    const list = $('#list');

    if (state.tab === 'contacts') {
        const items = [
            ...state.contacts.users.map((item) => ({ ...item, kind: 'user' })),
            ...state.contacts.rooms.map((item) => ({ ...item, kind: 'room' }))
        ];
        list.innerHTML = items.length ? items.map((item) => `
            <button class="list-item ${state.selectedContact?.id === item.id ? 'is-active' : ''}" data-contact="${esc(item.id)}" data-kind="${item.kind}">
                ${avatarHtml(item.id, item.name, item.kind === 'room' ? '群' : '友', item.kind === 'room' ? 'avatar--room' : '')}
                <span class="list-item__body">
                    <span class="list-item__top">
                        <span class="list-item__name">${esc(item.name || '未命名')}</span>
                        <span class="list-item__time">${esc(shortTime(item.update_time))}</span>
                    </span>
                    <span class="list-item__preview list-item__id">${esc(item.id)}</span>
                </span>
            </button>
        `).join('') : emptyList('还没有联系人记录，收到消息后会自动写入。');
    } else if (state.tab === 'mappings') {
        list.innerHTML = state.mappings.length ? state.mappings.map((item) => `
            <button class="list-item ${state.selectedMapping?.id === item.id ? 'is-active' : ''}" data-mapping="${item.id}">
                <span class="avatar avatar--room">${esc(initial(item.name, '映'))}</span>
                <span class="list-item__body">
                    <span class="list-item__top">
                        <span class="list-item__name">${esc(item.name)}</span>
                    </span>
                    <span class="list-item__preview list-item__id">${esc(item.receive_id)}</span>
                </span>
            </button>
        `).join('') : emptyList('还没有映射，右侧可以新增。');
    } else if (state.tab === 'sends') {
        list.innerHTML = state.sends.length ? state.sends.map((item) => `
            <button class="list-item" data-send="${item.send_id}">
                <span class="avatar ${item.type === 'text' ? '' : 'avatar--room'}">${typeIcon(item.type)}</span>
                <span class="list-item__body">
                    <span class="list-item__top">
                        <span class="list-item__name">${esc(typeName(item.type))} · ${esc(shortId(item.receive_id))}</span>
                        <span class="list-item__time">${esc(shortTime(item.create_time))}</span>
                    </span>
                    <span class="list-item__preview">${statusBadge(item.status)} ${esc(item.parameter?.text || item.parameter?.file_path || '')}</span>
                </span>
            </button>
        `).join('') : emptyList('还没有发送记录。');
    } else if (state.tab === 'messages') {
        const conversations = conversationList();
        list.innerHTML = conversations.length ? conversations.map((item) => {
            const name = contactName(item.id) || item.id;
            return `
                <button class="list-item ${state.selectedChat === item.id ? 'is-active' : ''}" data-chat="${esc(item.id)}">
                    ${avatarHtml(item.id, name, '聊')}
                    <span class="list-item__body">
                        <span class="list-item__top">
                            <span class="list-item__name">${esc(name)}</span>
                            <span class="list-item__time">${esc(shortTime(item.last?.message_time))}</span>
                        </span>
                        <span class="list-item__preview">${esc(String(item.last?.parsed?.title || item.last?.data || '').slice(0, 40))}</span>
                    </span>
                </button>
            `;
        }).join('') : emptyList('还没有收到消息。');
    } else {
        const stats = state.status?.database?.stats || [];
        list.innerHTML = stats.length ? stats.map((item) => `
            <div class="list-item">
                <span class="avatar avatar--sm">${esc(initial(item.item, '#'))}</span>
                <span class="list-item__body">
                    <span class="list-item__top">
                        <span class="list-item__name">${esc(statName(item.item, item.comment))}</span>
                        <span class="list-item__time">${esc(shortTime(item.value))}</span>
                    </span>
                    <span class="list-item__preview list-item__id">${esc(item.item)}</span>
                </span>
            </div>
        `).join('') : emptyList('数据库暂不可用。');
    }
};

const emptyList = (text) => `<div class="list-empty">${esc(text)}</div>`;

// 主视图

const viewHead = (title, sub) => {
    $('#viewTitle').textContent = title;
    $('#viewSub').textContent = sub;
};

const renderOverview = () => {
    const data = state.status;
    const info = data?.runtime?.login_info || {};
    const db = data?.database || {};
    const ports = data?.ports || {};

    viewHead('概览', 'MirrorChat 管理台');

    const statusCard = (label, ok, note) => `
        <div class="status-card">
            <span class="status-card__label">${esc(label)}</span>
            <span class="status-card__value ${ok === true ? 'is-ok' : ok === 'warn' ? 'is-warn' : ''}"><i></i>${ok === true ? '在线' : ok === 'warn' ? '部分可用' : '离线'}</span>
            <span class="status-card__note">${esc(note)}</span>
        </div>
    `;

    $('#viewBody').innerHTML = `
        <div class="section section--fill">
            <div class="profile">
                ${avatarHtml(info.id, info.name, '微', 'profile__avatar')}
                <div class="profile__body">
                    <h2 class="profile__name">${esc(info.name || '未登录')}</h2>
                    <p class="profile__id">${esc(info.id || '等待工作流连接微信客户端')}</p>
                    <p class="profile__meta">${info.account ? `账号 ${esc(info.account)}` : ''} ${data?.runtime?.update_time ? `· 更新于 ${esc(data.runtime.update_time)}` : ''}</p>
                </div>
                <button class="btn btn--ghost btn--small" id="overviewRefresh">刷新</button>
            </div>

            <div class="status-grid">
                ${statusCard('Hook 程序', ports.hook, `端口 ${ports.hook_port || 49152}`)}
                ${statusCard('工作流', ports.workflow, `端口 ${ports.workflow_port || 49153}`)}
                ${statusCard('数据库', Boolean(db.ok), db.ok ? 'PostgreSQL 已连接' : (db.error || '未连接'))}
                ${statusCard('Web 服务', true, `端口 ${ports.web_port || 8080}`)}
            </div>

            <div class="card card--fill">
                <div class="card__head">
                    <h3 class="card__title">最近发送</h3>
                    <button class="btn btn--ghost btn--small hidden" data-goto="sends">全部记录</button>
                </div>
                <div class="card__body">
                    ${renderSendTable(state.sends.slice(0, 8))}
                </div>
            </div>

            <div class="card terminal-card">
                <div class="card__head">
                    <h3 class="card__title">终端日志</h3>
                    <div class="terminal-actions">
                        <label class="toggle"><input type="checkbox" id="logAutoScroll" ${state.logAutoScroll ? 'checked' : ''}> 自动滚动</label>
                        <button class="btn btn--ghost btn--small" id="logClearBtn">清空</button>
                    </div>
                </div>
                <div class="terminal" id="terminal"></div>
            </div>
        </div>
    `;

    $('#overviewRefresh')?.addEventListener('click', () => {
        loadStatus();
        loadData().then(render);
    });
    $('#logAutoScroll')?.addEventListener('change', (e) => {
        state.logAutoScroll = e.target.checked;
    });
    $('#logClearBtn')?.addEventListener('click', async () => {
        await api('/api/logs', { method: 'DELETE' });
        state.logs = [];
        state.logAfter = 0;
        renderTerminal();
    });
    renderTerminal();
};

const renderTerminal = () => {
    const node = $('#terminal');
    if (!node) return;
    node.innerHTML = state.logs.length ? state.logs.map((item) => `
        <div class="log-row log-row--${esc(item.level)}">
            <span class="log-time">${esc(item.time.slice(11))}</span>
            <span class="log-level">${esc(item.level)}</span>
            <span class="log-source">[${esc(item.source)}]</span>
            <span class="log-msg">${esc(item.message)}</span>
        </div>
    `).join('') : `<div class="terminal-empty">等待日志…</div>`;
    if (state.logAutoScroll) {
        node.scrollTop = node.scrollHeight;
    }
};

const loadLogs = async () => {
    try {
        const data = await api(`/api/logs?after=${state.logAfter}&limit=300`);
        if (data.logs.length) {
            state.logs.push(...data.logs);
            state.logAfter = data.logs[data.logs.length - 1].id;
            if (state.logs.length > 1000) state.logs = state.logs.slice(-1000);
            if (state.tab === 'overview') renderTerminal();
        }
    } catch {
        // 忽略。
    }
};

const runPlugin = async (name) => {
    try {
        await api(`/api/plugins/${encodeURIComponent(name)}/run`, { method: 'POST' });
        toast(`已触发插件 ${name}`);
        state.logAfter = 0;
        state.logs = [];
        setTimeout(loadLogs, 1000);
    } catch (error) {
        toast(error.message, true);
    }
};

const renderPlugins = () => {
    viewHead('插件', '插件列表与运行日志');
    const body = $('#viewBody');
    const selected = state.plugins.find((p) => p.name === state.selectedPlugin);

    body.innerHTML = `
        <div class="section">
            <div class="card">
                <div class="card__head"><h3 class="card__title">插件</h3><span class="badge">${state.plugins.length}</span></div>
                <div class="plugin-list">
                    ${state.plugins.length ? state.plugins.map((p) => `
                        <button class="plugin-item ${state.selectedPlugin === p.name ? 'is-active' : ''}" data-plugin="${esc(p.name)}">
                            <span class="plugin-item__icon">${p.activated ? '▶' : '⏸'}</span>
                            <span class="plugin-item__body">
                                <span class="plugin-item__name">${esc(p.name)}</span>
                                <span class="plugin-item__desc">${esc(p.description || '无描述')}</span>
                            </span>
                            <span class="badge ${p.schedule ? 'badge--success' : ''}">${p.schedule ? '定时' : '事件'}</span>
                        </button>
                    `).join('') : `<div class="empty-state"><span class="empty-state__title">没有插件</span></div>`}
                </div>
            </div>

            ${selected ? `
                <div class="card">
                    <div class="card__head">
                        <h3 class="card__title">${esc(selected.name)}</h3>
                        <button class="btn btn--primary btn--small" data-run-plugin="${esc(selected.name)}">立即运行</button>
                    </div>
                    <div class="card__body">
                        <div class="plugin-meta">
                            <div class="plugin-meta__row"><span>入口</span><code>${esc(selected.entry || '-')}</code></div>
                            <div class="plugin-meta__row"><span>任务</span><code>${esc(selected.job || '-')}</code></div>
                            <div class="plugin-meta__row"><span>定时</span><code>${esc(selected.schedule || '无')}</code></div>
                            <div class="plugin-meta__row"><span>状态</span><code>${selected.activated ? '已激活' : '未激活'}</code></div>
                            <div class="plugin-meta__row"><span>目录</span><code>${esc(selected.directory)}</code></div>
                        </div>
                        <h4 class="plugin-subtitle">注册功能</h4>
                        <div class="plugin-handlers">
                            ${Object.entries(selected.handlers || {}).length ? Object.entries(selected.handlers).map(([event, funcs]) => `
                                <div class="plugin-handler">
                                    <span class="badge badge--success">${esc(event)}</span>
                                    <code>${funcs.map((f) => esc(f)).join(', ')}</code>
                                </div>
                            `).join('') : `<div class="hint">未注册事件处理器</div>`}
                        </div>
                        <h4 class="plugin-subtitle">日志</h4>
                        <div class="terminal terminal--plugin" id="pluginTerminal"></div>
                    </div>
                </div>
            ` : `<div class="card"><div class="empty-state"><span class="empty-state__title">选择一个插件查看详情</span></div></div>`}
        </div>
    `;

    const refreshPluginTerminal = () => {
        const node = $('#pluginTerminal');
        if (!node) return;
        const logs = state.logs.filter((l) => l.source === selected.name);
        node.innerHTML = logs.length ? logs.map((item) => `
            <div class="log-row log-row--${esc(item.level)}">
                <span class="log-time">${esc(item.time.slice(11))}</span>
                <span class="log-level">${esc(item.level)}</span>
                <span class="log-msg">${esc(item.message)}</span>
            </div>
        `).join('') : `<div class="terminal-empty">暂无该插件日志</div>`;
        node.scrollTop = node.scrollHeight;
    };
    refreshPluginTerminal();
    state._refreshPluginTerminal = refreshPluginTerminal;
};

const renderSendTable = (rows) => {
    if (!rows.length) {
        return `<div class="empty-state"><span class="empty-state__title">还没有发送记录</span><span class="empty-state__hint">在底部输入接收人和内容即可入队。</span></div>`;
    }
    return `
        <div class="table-wrap">
            <table class="table">
                <thead><tr><th>ID</th><th>类型</th><th>接收人</th><th>内容</th><th>状态</th><th>时间</th></tr></thead>
                <tbody>
                    ${rows.map((item) => {
                        const content = item.parameter?.text || item.parameter?.file_path || '';
                        return `
                        <tr>
                            <td>${esc(item.send_id)}</td>
                            <td>${esc(typeName(item.type))}</td>
                            <td class="table__mono"><span class="cell-ellipsis" title="${esc(item.receive_id)}">${esc(item.receive_id)}</span></td>
                            <td><span class="cell-ellipsis" title="${esc(content)}">${esc(content)}</span></td>
                            <td>${statusBadge(item.status)}</td>
                            <td class="table__mono">${esc(shortTime(item.create_time))}</td>
                        </tr>
                    `;
                    }).join('')}
                </tbody>
            </table>
        </div>
    `;
};

const renderContacts = () => {
    viewHead('联系人', '来自消息记录的微信好友与群聊');

    const item = state.selectedContact;
    if (!item) {
        $('#viewBody').innerHTML = `
            <div class="section">
                <div class="card">
                    <div class="empty-state">
                        <span class="empty-state__mark">${''}</span>
                        <span class="empty-state__title">选择一个联系人</span>
                        <span class="empty-state__hint">左侧列表来自已收到的消息。也可以直接使用已知 ID 发送消息。</span>
                    </div>
                </div>
            </div>
        `;
        return;
    }

    $('#viewBody').innerHTML = `
        <div class="section">
            <div class="profile">
                ${avatarHtml(item.id, item.name, item.kind === 'room' ? '群' : '友', `profile__avatar ${item.kind === 'room' ? 'avatar--room' : ''}`)}
                <div class="profile__body">
                    <h2 class="profile__name">${esc(item.name || '未命名')}</h2>
                    <p class="profile__id">${esc(item.id)}</p>
                    <p class="profile__meta">${item.kind === 'room' ? '群聊' : '好友'} · 更新于 ${esc(item.update_time || '-')}</p>
                </div>
            </div>

            <div class="card">
                <div class="card__head"><h3 class="card__title">快捷操作</h3></div>
                <div class="card__body btn-row">
                    <button class="btn btn--primary btn--small" data-use-target="${esc(item.id)}">填入发送目标</button>
                    <button class="btn btn--small" data-save-mapping="${esc(item.id)}" data-mapping-name="${esc(item.name || item.id)}">保存为映射</button>
                </div>
            </div>

            <div class="card">
                <div class="card__head"><h3 class="card__title">字段</h3></div>
                <div class="card__body">
                    <div class="table-wrap">
                        <table class="table">
                            <tbody>
                                ${Object.entries(item).map(([key, value]) => `
                                    <tr><th>${esc(key)}</th><td class="table__mono">${esc(value)}</td></tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
    `;
};

const renderMappings = () => {
    viewHead('映射管理', '把常用联系人/群 ID 映射为易记名称');
    const item = state.selectedMapping;

    $('#viewBody').innerHTML = `
        <div class="section">
            <div class="card">
                <div class="card__head">
                    <h3 class="card__title">${item ? `编辑映射 #${esc(item.id)}` : '新增映射'}</h3>
                    ${item ? '<button class="btn btn--ghost btn--small" id="mappingCancel">取消编辑</button>' : ''}
                </div>
                <div class="card__body">
                    <div class="form-grid">
                        <label class="field">
                            <span class="field-label">名称</span>
                            <input class="control" id="mappingName" placeholder="例如：文件传输助手" value="${esc(item?.name || '')}">
                        </label>
                        <label class="field">
                            <span class="field-label">接收人 / 群 ID</span>
                            <input class="control" id="mappingReceiveId" placeholder="wxid_xxx 或 xxx@chatroom" value="${esc(item?.receive_id || '')}">
                        </label>
                        <label class="field">
                            <span class="field-label">备注</span>
                            <input class="control" id="mappingNote" placeholder="可选" value="${esc(item?.note || '')}">
                        </label>
                    </div>
                    <div class="btn-row" style="margin-top: var(--t-space-4)">
                        <button class="btn btn--primary" id="mappingSave">${item ? '保存修改' : '新增映射'}</button>
                        ${item ? `<button class="btn btn--danger" id="mappingDelete">删除</button>` : ''}
                    </div>
                </div>
            </div>

            <div class="card">
                <div class="card__head"><h3 class="card__title">全部映射</h3><span class="badge">${state.mappings.length}</span></div>
                <div class="card__body">
                    ${state.mappings.length ? `
                        <div class="table-wrap">
                            <table class="table">
                                <thead><tr><th>ID</th><th>名称</th><th>接收人</th><th>备注</th><th>操作</th></tr></thead>
                                <tbody>
                                    ${state.mappings.map((row) => `
                                        <tr>
                                            <td>${esc(row.id)}</td>
                                            <td>${esc(row.name)}</td>
                                            <td class="table__mono">${esc(row.receive_id)}</td>
                                            <td>${esc(row.note || '')}</td>
                                            <td>
                                                <div class="btn-row">
                                                    <button class="btn btn--small btn--ghost" data-mapping-edit="${row.id}">编辑</button>
                                                    <button class="btn btn--small" data-use-target="${esc(row.receive_id)}">使用</button>
                                                </div>
                                            </td>
                                        </tr>
                                    `).join('')}
                                </tbody>
                            </table>
                        </div>
                    ` : `<div class="empty-state"><span class="empty-state__title">还没有映射</span><span class="empty-state__hint">填写上面的表单即可新增。</span></div>`}
                </div>
            </div>
        </div>
    `;

    $('#mappingSave')?.addEventListener('click', saveMapping);
    $('#mappingDelete')?.addEventListener('click', deleteMapping);
    $('#mappingCancel')?.addEventListener('click', () => {
        state.selectedMapping = null;
        render();
    });
};

const saveMapping = async () => {
    const name = $('#mappingName').value.trim();
    const receiveId = $('#mappingReceiveId').value.trim();
    const note = $('#mappingNote').value.trim() || null;
    if (!name || !receiveId) {
        toast('名称和接收人不能为空', true);
        return;
    }
    try {
        if (state.selectedMapping) {
            await api(`/api/mappings/${state.selectedMapping.id}`, {
                method: 'PUT',
                body: JSON.stringify({ name, receive_id: receiveId, note })
            });
            toast('映射已更新');
        } else {
            await api('/api/mappings', {
                method: 'POST',
                body: JSON.stringify({ name, receive_id: receiveId, note })
            });
            toast('映射已新增');
        }
        state.selectedMapping = null;
        await loadData();
        render();
    } catch (error) {
        toast(error.message, true);
    }
};

const deleteMapping = async () => {
    if (!state.selectedMapping) return;
    if (!confirm(`删除映射“${state.selectedMapping.name}”？`)) return;
    try {
        await api(`/api/mappings/${state.selectedMapping.id}`, { method: 'DELETE' });
        state.selectedMapping = null;
        toast('映射已删除');
        await loadData();
        render();
    } catch (error) {
        toast(error.message, true);
    }
};

const renderSends = () => {
    viewHead('发送记录', '消息队列与发送状态');
    $('#viewBody').innerHTML = `
        <div class="section">
            <div class="card">
                <div class="card__head"><h3 class="card__title">最近发送</h3><span class="badge">${state.sends.length}</span></div>
                <div class="card__body">${renderSendTable(state.sends)}</div>
            </div>
        </div>
    `;
};

const FILE_ICON = `<svg class="msg-file__icon" viewBox="0 0 32 40" aria-hidden="true">
    <path d="M4 0h16l8 8v28a4 4 0 0 1-4 4H4a4 4 0 0 1-4-4V4a4 4 0 0 1 4-4Z" fill="#ff9f2e"/>
    <path d="M20 0v8h8Z" fill="#ffc46b"/>
    <path d="M8 16h12v2H8zm0 6h12v2H8zm0 6h8v2H8z" fill="#fff"/>
</svg>`;

const renderMessageContent = (item) => {
    const fileName = String(item.text || '').split(/[\\/]/).pop();

    // 自己发送的文件/图片。
    if (item.dir === 'out') {
        if (item.type === 'image' && item.send_id) {
            return `<img class="msg-image" src="/api/send_file/${item.send_id}" alt="图片" loading="lazy">`;
        }
        if (item.type === 'video' && item.send_id) {
            return `<video class="msg-video" controls preload="none" src="/api/send_file/${item.send_id}"></video>`;
        }
        if (item.type === 'file' && item.send_id) {
            return `
                <a class="msg-file" href="/api/send_file/${item.send_id}" target="_blank" rel="noopener">
                    <div class="msg-file__body">
                        <div class="msg-file__title">${esc(fileName)}</div>
                        <div class="msg-file__size">${esc(item.status || '')}</div>
                    </div>
                    ${FILE_ICON}
                </a>
            `;
        }
        return esc(String(item.text || ''));
    }

    const parsed = item.parsed;
    if (!parsed) return esc(String(item.text || ''));

    if (parsed.kind === 'file') {
        return `
            <a class="msg-file" href="/api/file/${item.message_id}" target="_blank" rel="noopener">
                <div class="msg-file__body">
                    <div class="msg-file__title">${esc(parsed.title || '文件')}</div>
                    <div class="msg-file__size">${esc(parsed.desc || '')}</div>
                </div>
                ${FILE_ICON}
            </a>
        `;
    }
    if (parsed.kind === 'link') {
        return `
            <div class="msg-card">
                <div class="msg-card__body">
                    <div class="msg-card__title">${esc(parsed.title || '链接')}</div>
                    <div class="msg-card__desc">${esc(parsed.desc || '')}</div>
                    <div class="msg-card__url">${esc(parsed.url || '')}</div>
                </div>
            </div>
        `;
    }
    if (parsed.kind === 'video') {
        return `
            <video class="msg-video" controls preload="none" src="/api/media/${item.message_id}"></video>
        `;
    }
    if (parsed.kind === 'image') {
        return `<img class="msg-image" src="/api/media/${item.message_id}" alt="图片" loading="lazy">`;
    }
    if (parsed.kind === 'app') {
        return `
            <div class="msg-card">
                <div class="msg-card__body">
                    <div class="msg-card__title">${esc(parsed.title || '应用消息')}</div>
                    <div class="msg-card__desc">${esc(parsed.desc || '')}</div>
                </div>
            </div>
        `;
    }

    // 其它 XML 折叠展示。
    return `
        <details class="msg-raw">
            <summary>${esc(parsed.title || 'XML 消息')}</summary>
            <pre>${esc(String(item.text || ''))}</pre>
        </details>
    `;
};

const renderMessages = () => {
    const id = state.selectedChat;
    const name = contactName(id) || id || '';
    viewHead(name || '消息记录', id ? `${id}` : '微信客户端收到的消息');

    if (!id) {        $('#viewBody').innerHTML = `
            <div class="section">
                <div class="card">
                    <div class="empty-state">
                        <span class="empty-state__title">选择一个聊天</span>
                        <span class="empty-state__hint">左侧列表来自已收到的消息，点击后会自动填入发送目标。</span>
                    </div>
                </div>
            </div>
        `;
        return;
    }

    const rows = mergedMessages(id);
    const body = $('#viewBody');
    const nearBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 80;
    const prevTop = body.scrollTop;

    // 记录旧媒体节点，重绘后按 key 复用，避免视频重复加载。
    const oldNodes = new Map();
    body.querySelectorAll('.bubble-row').forEach((row) => {
        oldNodes.set(row.dataset.key, row);
    });

    const account = accountInfo();
    body.innerHTML = `
        <div class="section">
            ${rows.length ? `
                <div class="bubbles">
                    ${rows.map((item) => {
                        if (item.parsed && (item.parsed.kind === 'system' || item.parsed.kind === 'revoke')) {
                            return `<div class="msg-system">${esc(item.parsed.title)}</div>`;
                        }
                        const key = item.dir === 'out' ? `out-${item.send_id}` : `in-${item.message_id}`;
                        return `
                        <div class="bubble-row ${item.dir === 'out' ? 'is-out' : ''}" data-key="${esc(key)}">
                            ${item.dir === 'out'
                                ? avatarHtml(account.id, account.name, '我', 'avatar--sm')
                                : avatarHtml(item.who, contactName(item.who), '对', 'avatar--sm')}
                            <div class="bubble">
                                ${renderMessageContent(item)}
                                <div class="bubble__meta">${esc(shortTime(item.time))} · ${esc(typeName(item.type))}${item.status ? ` · ${esc(item.status)}` : ''}</div>
                            </div>
                        </div>
                    `;
                    }).join('')}
                </div>
            ` : `<div class="card"><div class="empty-state"><span class="empty-state__title">还没有聊天记录</span><span class="empty-state__hint">在下方输入框发送第一条消息。</span></div></div>`}
        </div>
    `;

    // 复用旧的媒体节点（视频/图片），避免重绘重新加载。
    body.querySelectorAll('.bubble-row').forEach((row) => {
        const old = oldNodes.get(row.dataset.key);
        if (!old) return;
        const oldMedia = old.querySelector('video, img');
        const newMedia = row.querySelector('video, img');
        if (oldMedia && newMedia && oldMedia.getAttribute('src') === newMedia.getAttribute('src')) {
            newMedia.replaceWith(oldMedia);
        }
    });
    body.dataset.renderedFor = id;

    // 滚动：只有主动滚到底部或用户本来就在底部时才跟随。
    // 重绘前如果用户已经向上翻看历史，不要因为重绘把它拉回底部。
    if (state.scrollToBottom && state.scrollTarget === id) {
        body.scrollTop = body.scrollHeight;
        state.scrollToBottom = false;
        state.scrollTarget = null;
    } else if (nearBottom && prevTop > 0) {
        body.scrollTop = body.scrollHeight;
    } else {
        body.scrollTop = prevTop;
    }
};

const render = () => {
    $$('.rail__btn').forEach((btn) => btn.classList.toggle('is-active', btn.dataset.tab === state.tab));
    $('#composer').classList.toggle('hidden', state.tab !== 'messages');
    $('.chat__status').classList.toggle('hidden', state.tab !== 'overview');
    $('#hsplitter').classList.toggle('hidden', state.tab !== 'messages');
    renderList();
    if (state.tab === 'overview') renderOverview();
    else if (state.tab === 'contacts') renderContacts();
    else if (state.tab === 'mappings') renderMappings();
    else if (state.tab === 'sends') renderSends();
    else if (state.tab === 'messages') renderMessages();
    else if (state.tab === 'plugins') renderPlugins();
};

const renderKeepScroll = () => {
    const list = $('#list');
    const body = $('#viewBody');
    const listTop = list.scrollTop;
    const bodyTop = body.scrollTop;
    const keepBottom = state.scrollToBottom;
    render();
    list.scrollTop = listTop;
    if (!keepBottom) {
        body.scrollTop = bodyTop;
    }
};

// 发送框

const updateSendButton = () => {
    $('#sendBtn').disabled = $('#sendText').value.trim().length === 0;
};

const autoGrow = () => {
    const node = $('#sendText');
    node.style.height = 'auto';
    node.style.height = `${Math.min(node.scrollHeight, 160)}px`;
};

const openChat = (receiveId) => {
    $('#sendTarget').value = receiveId;
    if (state.tab === 'messages') {
        state.selectedChat = receiveId;
    }
    state.scrollToBottom = true;
};

const sendMessage = async () => {
    const target = $('#sendTarget').value.trim();
    const text = $('#sendText').value.trim();

    if (!target) {
        toast('请先选择联系人或填写接收人 ID', true);
        return;
    }
    if (!text) {
        toast('请填写消息内容', true);
        return;
    }

    const button = $('#sendBtn');
    button.disabled = true;
    try {
        const data = await api('/api/send', {
            method: 'POST',
            body: JSON.stringify({ receive_id: target, type: 'text', text })
        });
        toast(`已加入队列 #${data.send_id}`);
        openChat(data.receive_id);
        $('#sendText').value = '';
        autoGrow();
        await loadData();
        render();
    } catch (error) {
        toast(error.message, true);
    } finally {
        updateSendButton();
    }
};

const uploadAndSend = async (file) => {
    const target = $('#sendTarget').value.trim();
    if (!target) {
        toast('请先选择联系人', true);
        return;
    }

    try {
        // 上传到本地缓存目录。
        const form = new FormData();
        form.append('file', file);
        const response = await fetch('/api/upload', { method: 'POST', body: form });
        const uploaded = await response.json();
        if (!response.ok || uploaded.ok === false) {
            throw new Error(uploaded?.error || '上传失败');
        }

        // 立即入队发送。
        const mime = String(file.type || '');
        const type = mime.startsWith('image/') ? 'image'
            : mime.startsWith('video/') ? 'video'
                : 'file';
        const data = await api('/api/send', {
            method: 'POST',
            body: JSON.stringify({
                receive_id: target,
                type,
                file_path: uploaded.path
            })
        });
        toast(`已加入队列 #${data.send_id}`);
        openChat(data.receive_id);
        await loadData();
        render();
    } catch (error) {
        toast(error.message, true);
    }
};

// 事件

const bindEvents = () => {
    $$('.rail__btn').forEach((btn) => {
        btn.addEventListener('click', async () => {
            state.tab = btn.dataset.tab;
            state.search = '';
            $('#searchInput').value = '';
            state.selectedContact = null;
            state.selectedMapping = null;
            state.selectedChat = null;
            state.logAfter = 0;
            state.logs = [];
            await loadLogs();
            await loadData();
            render();
        });
    });

    $('#refreshBtn').addEventListener('click', async () => {
        await Promise.all([loadStatus(), loadData()]);
        renderKeepScroll();
    });

    let searchTimer = null;
    $('#searchInput').addEventListener('input', (event) => {
        state.search = event.target.value.trim();
        clearTimeout(searchTimer);
        searchTimer = setTimeout(async () => {
            if (state.tab !== 'contacts') return;
            await loadData();
            render();
        }, 220);
    });

    document.addEventListener('click', async (event) => {
        const plugin = event.target.closest('[data-plugin]');
        if (plugin) {
            state.selectedPlugin = plugin.dataset.plugin;
            render();
            return;
        }

        const runBtn = event.target.closest('[data-run-plugin]');
        if (runBtn) {
            runPlugin(runBtn.dataset.runPlugin);
            return;
        }

        const chat = event.target.closest('[data-chat]');
        if (chat) {
            selectChat(chat.dataset.chat);
            render();
            return;
        }

        const contact = event.target.closest('[data-contact]');
        if (contact) {
            const id = contact.dataset.contact;
            const kind = contact.dataset.kind;
            const rows = kind === 'room' ? state.contacts.rooms : state.contacts.users;
            state.selectedContact = { ...rows.find((item) => item.id === id), kind };
            render();
            return;
        }

        const mapping = event.target.closest('[data-mapping]');
        if (mapping) {
            state.selectedMapping = state.mappings.find((item) => String(item.id) === mapping.dataset.mapping);
            render();
            return;
        }

        const mappingEdit = event.target.closest('[data-mapping-edit]');
        if (mappingEdit) {
            state.selectedMapping = state.mappings.find((item) => String(item.id) === mappingEdit.dataset.mappingEdit);
            render();
            return;
        }

        const useTarget = event.target.closest('[data-use-target]');
        if (useTarget) {
            $('#sendTarget').value = useTarget.dataset.useTarget;
            $('#sendTarget').focus();
            toast('已填入发送目标');
            return;
        }

        const saveAsMapping = event.target.closest('[data-save-mapping]');
        if (saveAsMapping) {
            state.tab = 'mappings';
            state.selectedMapping = null;
            await loadData();
            render();
            $('#mappingName').value = saveAsMapping.dataset.mappingName;
            $('#mappingReceiveId').value = saveAsMapping.dataset.saveMapping;
            $('#mappingName').focus();
            return;
        }

        const goTo = event.target.closest('[data-goto]');
        if (goTo) {
            return;
        }
    });

    $('#emojiBtn').addEventListener('click', () => {
        const node = $('#sendText');
        node.value += '🙂';
        node.focus();
        updateSendButton();
    });

    $('#attachBtn').addEventListener('click', () => $('#filePicker').click());
    $('#filePicker').addEventListener('change', async (event) => {
        const file = event.target.files[0];
        event.target.value = '';
        if (file) {
            await uploadAndSend(file);
        }
    });

    $('#sendBtn').addEventListener('click', sendMessage);

    $('#sendText').addEventListener('input', () => {
        autoGrow();
        updateSendButton();
    });
    $('#sendText').addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            sendMessage();
        }
    });
};

const bindHsplitter = () => {
    const hsplitter = $('#hsplitter');
    const composer = $('#composer');
    const chat = $('.chat');
    const body = $('#viewBody');
    if (!hsplitter || !composer) return;

    // 从底部开始计算输入框高度。
    let baseHeight = composer.getBoundingClientRect().height || 220;
    let dragging = false;
    let startY = 0;
    let startHeight = 0;
    let startScrollTop = 0;
    let startScrollHeight = 0;

    hsplitter.addEventListener('pointerdown', (event) => {
        dragging = true;
        try {
            hsplitter.setPointerCapture(event.pointerId);
        } catch {
            // 合成事件忽略。
        }
        startY = event.clientY;
        startHeight = startHeight || composer.getBoundingClientRect().height || 220;
        startScrollTop = body.scrollTop;
        startScrollHeight = body.scrollHeight;
        document.body.classList.add('is-resizing-v');
        event.preventDefault();
    });

    hsplitter.addEventListener('pointermove', (event) => {
        if (!dragging) return;
        const maxHeight = Math.max(160, chat.getBoundingClientRect().height - 120);
        const height = Math.round(Math.min(Math.max(startHeight + (startY - event.clientY), 120), maxHeight));
        composer.style.height = `${height}px`;
        composer.style.minHeight = `${height}px`;
        chat.style.setProperty('--composer-h', `${height}px`);
    });

    const stop = () => {
        if (!dragging) return;
        dragging = false;
        document.body.classList.remove('is-resizing-v');
        // 拖动输入框后，保持消息区域原本的底部位置。
        const shrunk = body.scrollHeight < startScrollHeight;
        if (shrunk) {
            body.scrollTop = body.scrollHeight;
        } else {
            body.scrollTop = startScrollTop;
        }
    };

    hsplitter.addEventListener('pointerup', stop);
    hsplitter.addEventListener('pointercancel', stop);

    // 初始高度写入。
    const syncChatHeight = () => {
        const height = composer.getBoundingClientRect().height;
        chat.style.setProperty('--composer-h', `${height}px`);
        baseHeight = height;
    };
    requestAnimationFrame(syncChatHeight);
    window.addEventListener('resize', syncChatHeight);
};

// 侧栏拖拽

const bindSplitter = () => {
    const splitter = $('#splitter');
    if (!$('.splitter')) return;

    const root = document.documentElement;
    let dragging = false;

    // 恢复宽度。
    const saved = localStorage.getItem('mirrorchat.sidebarWidth');
    if (saved) {
        root.style.setProperty('--t-sidebar-w', `${saved}px`);
    }

    // 拖拽。
    splitter.addEventListener('pointerdown', (event) => {
        dragging = true;
        try {
            splitter.setPointerCapture(event.pointerId);
        } catch {
            // 合成事件没有真实指针时忽略。
        }
        document.body.classList.add('is-resizing');
        event.preventDefault();
    });

    splitter.addEventListener('pointermove', (event) => {
        if (!dragging) return;
        const railWidth = $('.rail')?.getBoundingClientRect().width || 64;
        const maxWidth = Math.min(560, window.innerWidth * 0.45);
        const width = Math.round(Math.min(Math.max(event.clientX - railWidth, 220), maxWidth));
        root.style.setProperty('--t-sidebar-w', `${width}px`);
    });

    const stop = () => {
        if (!dragging) return;
        dragging = false;
        document.body.classList.remove('is-resizing');
        const width = parseInt(getComputedStyle(root).getPropertyValue('--t-sidebar-w'), 10);
        localStorage.setItem('mirrorchat.sidebarWidth', String(width));
    };

    splitter.addEventListener('pointerup', stop);
    splitter.addEventListener('pointercancel', stop);
};

// 启动

const boot = async () => {
    bindEvents();
    bindSplitter();
    bindHsplitter();
    await loadStatus();
    await loadData();
    await loadLogs();
    render();
    setInterval(loadStatus, 15000);
    setInterval(async () => {
        if (document.visibilityState !== 'visible') return;
        await loadLogs();
        if (state.tab === 'plugins' && state._refreshPluginTerminal) state._refreshPluginTerminal();
        if (state.tab !== 'messages' && state.tab !== 'sends') return;
        const changed = await loadData();
        if (changed) {
            renderKeepScroll();
        }
    }, 3000);
    $('#brandImg')?.addEventListener('error', () => {
        $('#brandImg').classList.add('hidden');
        $('#brandIcon').classList.remove('hidden');
    });
};

boot();
