const API_BASE = 'http://localhost:8000/api';
const SESSION_KEY = 'wastenot_command_session';
const DONOR_KEY = 'wastenot_donor_id';
const LANGUAGE_KEY = 'wastenot_language';
const STRINGS = {
    en: {
        tagline: 'Food rescue coordination, directed by you',
        donor_id: 'Donor ID',
        optional: 'optional',
        agent_map: 'Agent Map',
        view_trace: 'View Last Run Trace',
        load_fixture: 'Load accounting fixture',
        new_conversation: 'New conversation',
        simulation_only: 'SIMULATION ONLY.',
        simulation_banner: 'This synthetic accounting fixture does not call AWS or create real dispatch, delivery, notification, or impact records. Use “New conversation” for the live agent.',
        command_agent: 'Command the agent',
        command_helper: 'Describe the task in your own words. The agent will choose whether tools are needed.',
        your_instruction: 'Your instruction',
        command_placeholder: 'What would you like WasteNot to do?',
        send: 'Send',
        keyboard_hint: 'Enter to send · Shift+Enter for a new line',
        session: 'Session:',
        safety: 'Safety',
        efficiency: 'Efficiency',
        speed: 'Speed',
        notify: 'Notify',
        tool_activity: 'Tool activity',
        tool_activity_empty: 'Tool activity will appear here when the agent uses tools.',
        operation_data: 'Live operation data',
        operation_empty: 'Results will appear here as you give the agent tasks.',
        evaluation: 'Evaluation',
        evaluation_empty: 'Score will appear after the agent completes a task.',
        safety_note: 'Dispatch requires a food-safety check and valid check tokens. The agent should ask when it needs missing details or confirmation.',
        location_detecting: '📍 Detecting...',
        location_last: '📍 Last known location',
        location_not_set: '📍 Location not set',
        greeting: 'Ready. Tell me what you need, and I’ll use the available tools when the task calls for them.',
        fixture_greeting: 'The 50-portion accounting fixture is loaded. It allocates 25 + 15 portions and leaves 10 unplaced. This is QA-only; no delivery is confirmed and no impact is credited.',
        fixture_heading: 'Portion accounting · simulation only',
        synthetic_fixture: 'Synthetic QA fixture; no real records.',
        live_accounting_heading: 'Portion close-out',
        planned_portions: 'Planned for recipients',
        pending_confirmation: 'Awaiting recipient confirmation',
        safety_refused: 'Refused for safety',
        overaccounted: 'Over-accounted',
        closeout_open: 'Open · awaiting close-out',
        closeout_closed: 'Closed · all portions reconciled',
        closeout_review: 'Review required · refusal quantities are incomplete',
        closeout_notice: 'Planned portions are not counted as rescued. Only recipient-confirmed deliveries count.',
        available: 'Available',
        planned_pending: 'planned, pending confirmation',
        unplaced: 'Unplaced',
        delivered: 'Delivered',
        refused: 'refused',
        unaccounted: 'Unaccounted',
        reconciliation: 'Reconciliation: 50 = 25 + 15 planned + 10 unplaced. Planned portions are not counted as rescued.',
        donations: 'Donations / trays',
        item: 'Item',
        portions: 'portions',
        food: 'food',
        recipient_matches: 'Recipient matches',
        recipient: 'Recipient',
        deliveries: 'Deliveries',
        confirmed: 'confirmed',
        pending: 'pending',
        dispatch: 'Dispatch',
        updated: 'Updated',
        driver: 'Driver',
        impact: 'Impact',
        meals_rescued: 'meals rescued',
        portions_refused: 'portions refused',
        no_operational_data: 'No operational data yet. Results will appear here as you give the agent tasks.',
        starting_session: 'Starting a clean session...',
        loading_fixture: 'Loading the QA fixture...',
        ready: 'Ready',
        fixture_status: 'QA fixture · no live tools',
        working: 'Working on your request...',
        request_failed: 'Request failed',
        starting_failed: 'Could not start a session',
        tool_activity_missing: 'Tool activity will appear here when the agent uses tools.',
        done: 'Done',
        used: 'used'
    },
    ar: {
        tagline: 'تنسيق إنقاذ الطعام بإشرافك',
        donor_id: 'معرّف المتبرع',
        optional: 'اختياري',
        agent_map: 'خريطة الوكيل',
        view_trace: 'عرض سجل التشغيل الأخير',
        load_fixture: 'تحميل بيانات المحاسبة التجريبية',
        new_conversation: 'محادثة جديدة',
        simulation_only: 'محاكاة فقط.',
        simulation_banner: 'هذه بيانات اصطناعية للاختبار ولا تستدعي AWS أو تنشئ سجلات حقيقية للتوزيع أو التسليم أو الإشعارات أو الأثر. اختر «محادثة جديدة» لاستخدام الوكيل المباشر.',
        command_agent: 'وجّه الوكيل',
        command_helper: 'اكتب المهمة بلغتك؛ وسيحدد الوكيل ما إذا كانت الأدوات مطلوبة.',
        your_instruction: 'تعليماتك',
        command_placeholder: 'ما المهمة التي تريد من WasteNot تنفيذها؟',
        send: 'إرسال',
        keyboard_hint: 'Enter للإرسال · Shift+Enter لسطر جديد',
        session: 'الجلسة:',
        safety: 'السلامة',
        efficiency: 'الكفاءة',
        speed: 'السرعة',
        notify: 'الإشعارات',
        tool_activity: 'نشاط الأدوات',
        tool_activity_empty: 'سيظهر نشاط الأدوات هنا عند استخدامها.',
        operation_data: 'بيانات التشغيل المباشرة',
        operation_empty: 'ستظهر النتائج هنا عند تكليف الوكيل بمهام.',
        evaluation: 'التقييم',
        evaluation_empty: 'ستظهر النتيجة بعد إكمال الوكيل للمهمة.',
        safety_note: 'يتطلب التوزيع فحص سلامة الطعام ورموز تحقق صالحة. ينبغي للوكيل طلب التفاصيل أو التأكيد عند الحاجة.',
        location_detecting: '📍 جارٍ تحديد الموقع...',
        location_last: '📍 آخر موقع معروف',
        location_not_set: '📍 لم يُحدّد الموقع',
        greeting: 'أنا جاهز. أخبرني بما تحتاج إليه، وسأستخدم الأدوات المتاحة عند الحاجة.',
        fixture_greeting: 'تم تحميل بيانات المحاسبة التجريبية لـ50 حصة: خُصصت 25 و15 حصة، وبقيت 10 حصص دون تخصيص. هذه بيانات اختبار فقط؛ لم يُؤكّد أي تسليم ولم يُحتسب أي أثر.',
        fixture_heading: 'محاسبة الحصص · محاكاة فقط',
        synthetic_fixture: 'بيانات اختبار اصطناعية؛ لا تمثل سجلات حقيقية.',
        live_accounting_heading: 'إقفال حساب الحصص',
        planned_portions: 'مخطط تسليمها للجهات',
        pending_confirmation: 'بانتظار تأكيد الجهة المستفيدة',
        safety_refused: 'مرفوضة لأسباب تتعلق بالسلامة',
        overaccounted: 'الزيادة في الحصص المحسوبة',
        closeout_open: 'مفتوح · بانتظار الإقفال',
        closeout_closed: 'مغلق · تمت مطابقة جميع الحصص',
        closeout_review: 'يتطلب المراجعة · كميات الرفض غير مكتملة',
        closeout_notice: 'لا تُحتسب الحصص المخططة كوجبات تم إنقاذها. لا تُحتسب إلا عمليات التسليم التي أكّدتها الجهة المستفيدة.',
        available: 'المتاح',
        planned_pending: 'مخطط لها، بانتظار التأكيد',
        unplaced: 'غير مخصصة',
        delivered: 'تم تسليمها',
        refused: 'مرفوضة',
        unaccounted: 'غير محسوبة',
        reconciliation: 'المطابقة: 50 = 25 + 15 حصة مخططة + 10 غير مخصصة. لا تُحتسب الحصص المخططة كوجبات تم إنقاذها.',
        donations: 'التبرعات / الصواني',
        item: 'عنصر',
        portions: 'حصة',
        food: 'طعام',
        recipient_matches: 'الجهات المستفيدة المطابقة',
        recipient: 'الجهة المستفيدة',
        deliveries: 'عمليات التسليم',
        confirmed: 'مؤكد',
        pending: 'قيد الانتظار',
        dispatch: 'التوزيع',
        updated: 'تم التحديث',
        driver: 'السائق',
        impact: 'الأثر',
        meals_rescued: 'وجبة تم إنقاذها',
        portions_refused: 'حصة مرفوضة',
        no_operational_data: 'لا توجد بيانات تشغيلية بعد. ستظهر النتائج هنا عند تكليف الوكيل بمهام.',
        starting_session: 'جارٍ بدء جلسة جديدة...',
        loading_fixture: 'جارٍ تحميل بيانات الاختبار...',
        ready: 'جاهز',
        fixture_status: 'بيانات اختبار · لا أدوات مباشرة',
        working: 'جارٍ تنفيذ طلبك...',
        request_failed: 'فشل الطلب',
        starting_failed: 'تعذر بدء الجلسة',
        tool_activity_missing: 'سيظهر نشاط الأدوات هنا عند استخدامها.',
        done: 'اكتمل',
        used: 'الأدوات المستخدمة'
    }
};
let currentSession = null;
let currentState = {};
let eventPollInterval = null;
let isSending = false;
let donorLocation = null;
let locationStatus = 'default';
let currentLanguage = localStorage.getItem(LANGUAGE_KEY) === 'ar' ? 'ar' : 'en';

function t(key) {
    return STRINGS[currentLanguage][key] || STRINGS.en[key] || key;
}

function setLanguage(language) {
    currentLanguage = language === 'ar' ? 'ar' : 'en';
    localStorage.setItem(LANGUAGE_KEY, currentLanguage);
    document.documentElement.lang = currentLanguage;
    document.documentElement.dir = currentLanguage === 'ar' ? 'rtl' : 'ltr';
    document.querySelectorAll('[data-i18n]').forEach(element => {
        const key = element.dataset.i18n;
        if (STRINGS[currentLanguage][key]) element.textContent = t(key);
    });
    document.querySelectorAll('[data-i18n-placeholder]').forEach(element => {
        element.placeholder = t(element.dataset.i18nPlaceholder);
    });
    document.getElementById('language-en').setAttribute('aria-pressed', String(currentLanguage === 'en'));
    document.getElementById('language-ar').setAttribute('aria-pressed', String(currentLanguage === 'ar'));
    document.querySelector('[role="group"][aria-label="Language"]').setAttribute(
        'aria-label',
        currentLanguage === 'ar' ? 'اللغة' : 'Language'
    );
    renderLocationPill(locationStatus);
    document.querySelectorAll('#conversation [data-role]').forEach(article => {
        const label = article.querySelector('.message-label');
        if (label) label.textContent = article.dataset.role === 'user'
            ? (currentLanguage === 'ar' ? 'أنت' : 'You')
            : 'WasteNot';
    });
    renderState();
}

function initLocation() {
    if (!navigator.geolocation) {
        donorLocation = null;
        renderLocationPill('default');
        return;
    }
    navigator.geolocation.getCurrentPosition(
        pos => {
            donorLocation = { lat: pos.coords.latitude, lng: pos.coords.longitude };
            localStorage.setItem('wastenot_location', JSON.stringify(donorLocation));
            renderLocationPill('detected');
        },
        () => {
            const saved = localStorage.getItem('wastenot_location');
            donorLocation = saved ? JSON.parse(saved) : null;
            renderLocationPill(saved ? 'saved' : 'default');
        },
        { timeout: 5000 }
    );
}

function renderLocationPill(type) {
    const pill = document.getElementById('location-pill');
    if (!pill) return;
    const labels = {
        saved: t('location_last'),
        default: t('location_not_set')
    };
    if (type === 'detected' && donorLocation) {
        labels.detected = `📍 ${donorLocation.lat.toFixed(4)}, ${donorLocation.lng.toFixed(4)}`;
    }
    locationStatus = type;
    pill.textContent = labels[type] || labels.default;
    pill.className = `location-pill ${type === 'detected' ? 'location-detected' : 'location-default'}`;
}

function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
    })[char]);
}

async function apiCall(endpoint, method = 'GET', body = null) {
    const options = {method, headers: {'Content-Type': 'application/json'}};
    if (body) options.body = JSON.stringify(body);
    const response = await fetch(`${API_BASE}${endpoint}`, options);
    if (!response.ok) {
        const detail = await response.text();
        throw new Error(`API ${response.status}: ${detail || response.statusText}`);
    }
    return response.json();
}

async function init() {
    setLanguage(currentLanguage);
    initLocation();
    const donorInput = document.getElementById('donor-id');
    donorInput.value = localStorage.getItem(DONOR_KEY) || '';
    currentSession = localStorage.getItem(SESSION_KEY);
    if (!currentSession) {
        await startNewSession();
        return;
    }

    document.getElementById('session-id').textContent = `${currentSession.slice(0, 20)}...`;
    loadMessages();
    await refreshState();
    startEventPolling();
}

async function startNewSession(scenario = 'empty') {
    try {
        setStatus(scenario === 'empty' ? t('starting_session') : t('loading_fixture'));
        const result = await apiCall('/reset', 'POST', {scenario});
        currentSession = result.session_id;
        localStorage.setItem(SESSION_KEY, currentSession);
        document.getElementById('session-id').textContent = `${currentSession.slice(0, 20)}...`;
        document.getElementById('conversation').replaceChildren();
        document.getElementById('activity-list').replaceChildren();
        localStorage.removeItem(messageKey());
        currentState = await apiCall(`/state?session_id=${encodeURIComponent(currentSession)}`);
        renderState();
        addMessage(
            'assistant',
            result.simulation_only
                ? t('fixture_greeting')
                : t('greeting')
        );
        startEventPolling();
        setStatus(result.simulation_only ? t('fixture_status') : t('ready'));
        if (!result.simulation_only) document.getElementById('command').focus();
    } catch (error) {
        setStatus(`${t('starting_failed')}: ${error.message}`, true);
    }
}

function messageKey() {
    return `wastenot_messages_${currentSession}`;
}

function loadMessages() {
    const conversation = document.getElementById('conversation');
    conversation.replaceChildren();
    try {
        const messages = JSON.parse(localStorage.getItem(messageKey()) || '[]');
        for (const message of messages) {
            addMessage(message.role, message.content, message.tools, false);
        }
    } catch (error) {
        console.warn('Could not restore saved conversation:', error);
    }
    if (!conversation.childElementCount) {
        addMessage('assistant', t('greeting'));
    }
}

function saveMessages() {
    const messages = [...document.querySelectorAll('#conversation [data-role]')].map(element => ({
        role: element.dataset.role,
        content: element.querySelector('.message-content').textContent,
        tools: (element.dataset.tools || '').split(',').filter(Boolean)
    }));
    localStorage.setItem(messageKey(), JSON.stringify(messages));
}

function addMessage(role, content, tools = [], persist = true) {
    const conversation = document.getElementById('conversation');
    const article = document.createElement('article');
    const isUser = role === 'user';
    article.dataset.role = role;
    article.dataset.tools = tools.join(',');
    article.className = `message ${isUser ? 'message-user' : 'message-agent'}`;

    const label = document.createElement('div');
    label.className = 'message-label';
    label.textContent = isUser ? (currentLanguage === 'ar' ? 'أنت' : 'You') : 'WasteNot';

    const body = document.createElement('p');
    body.className = 'message-content';
    body.textContent = content;
    article.append(label, body);

    if (tools.length) {
        const toolList = document.createElement('div');
        toolList.className = 'tool-badges';
        for (const tool of tools) {
            const badge = document.createElement('span');
            badge.className = 'tool-badge';
            badge.textContent = tool;
            toolList.append(badge);
        }
        article.append(toolList);
    }

    conversation.append(article);
    conversation.scrollTop = conversation.scrollHeight;
    if (persist) saveMessages();
}

function setStatus(message, isError = false) {
    const status = document.getElementById('status');
    status.textContent = message;
    status.classList.toggle('status-error', isError);
}

async function sendCommand(event) {
    event.preventDefault();
    if (isSending) return;

    const input = document.getElementById('command');
    const prompt = input.value.trim();
    if (!prompt) return;

    isSending = true;
    input.value = '';
    document.getElementById('send-command').disabled = true;
    addMessage('user', prompt);
    setStatus(t('working'));

    try {
        const result = await apiCall('/chat', 'POST', {
            prompt,
            session_id: currentSession,
            language: currentLanguage,
            donor_id: document.getElementById('donor-id').value.trim() || null,
            location: donorLocation
        });
        const response = result.response || result.error || 'The agent returned no response.';
        const tools = (result.tool_calls || []).map(call => call.tool).filter(Boolean);
        addMessage('assistant', response, tools);
        if (result.status === 'error' || result.status === 'timeout') {
            setStatus(`Request ${result.status}: ${response}`, true);
        } else {
            setStatus(tools.length ? `${t('done')} · ${t('used')} ${tools.join(', ')}` : t('done'));
        }

        // Save last trace for the trace viewer
        if (result.tool_calls && result.tool_calls.length > 0) {
            localStorage.setItem('wastenot_last_trace', JSON.stringify({
                tool_calls: result.tool_calls,
                timestamp: new Date().toISOString(),
                prompt: prompt.slice(0, 100)
            }));
            const traceBtn = document.getElementById('view-trace-btn');
            if (traceBtn) traceBtn.style.display = 'inline-block';
        }

        await refreshState();
        await refreshEvaluation();
        await refreshEvents();
    } catch (error) {
        addMessage('assistant', `${t('request_failed')}: ${error.message}`);
        setStatus(t('request_failed'), true);
    } finally {
        isSending = false;
        document.getElementById('send-command').disabled = Boolean(currentState.simulation_only);
        input.focus();
    }
}

async function refreshState() {
    if (!currentSession) return;
    currentState = await apiCall(`/state?session_id=${encodeURIComponent(currentSession)}`);
    renderState();
}

function renderState() {
    const panel = document.getElementById('state-content');
    const simulationOnly = Boolean(currentState.simulation_only);
    const banner = document.getElementById('session-mode-banner');
    const command = document.getElementById('command');
    const sendButton = document.getElementById('send-command');
    banner.classList.toggle('hidden', !simulationOnly);
    command.disabled = simulationOnly;
    sendButton.disabled = simulationOnly;

    if (simulationOnly) {
        const accounting = currentState.portion_accounting || {};
        const allocations = accounting.allocations || [];
        panel.innerHTML = `
            <section class="state-group">
                <h3>${escapeHtml(t('fixture_heading'))}</h3>
                <p>${escapeHtml(t('synthetic_fixture'))}</p>
                <ul>
                    <li>${escapeHtml(t('available'))}: ${escapeHtml(accounting.available_portions ?? 0)}</li>
                    ${allocations.map(item => `<li>${escapeHtml(item.recipient_name)} · ${escapeHtml(item.portions)} ${escapeHtml(t('portions'))} ${escapeHtml(t('planned_pending'))}</li>`).join('')}
                    <li>${escapeHtml(t('unplaced'))}: ${escapeHtml(accounting.unplaced_portions ?? 0)}</li>
                    <li>${escapeHtml(t('delivered'))}: ${escapeHtml(accounting.delivered_portions ?? 0)} · ${escapeHtml(t('refused'))}: ${escapeHtml(accounting.refused_portions ?? 0)}</li>
                    <li>${escapeHtml(t('unaccounted'))}: ${escapeHtml(accounting.unaccounted_portions ?? 0)}</li>
                </ul>
                <p>${escapeHtml(t('reconciliation'))}</p>
            </section>`;
        return;
    }

    const groups = [
        [t('donations'), currentState.trays || [], item =>
            `${item.tray_id || item.id || t('item')} · ${item.portions ?? '?'} ${t('portions')} · ${item.food_type || t('food')}${item.status ? ` · ${item.status}` : ''}`],
        [t('recipient_matches'), currentState.matches || [], item =>
            `${item.recipient_name || item.recipient_id || t('recipient')} · ${item.portions ?? '?'} ${t('portions')}${item.distance_km != null ? ` · ${item.distance_km} km` : ''}`],
        [t('deliveries'), currentState.deliveries || [], item =>
            `${item.recipient_id || t('recipient')} · ${item.quantity ?? '?'} ${t('portions')} · ${item.confirmed ? t('confirmed') : t('pending')}`]
    ];
    const sections = [];

    const accounting = currentState.portion_accounting;
    if (accounting && Array.isArray(accounting.batches) && accounting.batches.length) {
        const statusLabel = accounting.status === 'closed'
            ? t('closeout_closed')
            : accounting.status === 'needs_review'
                ? t('closeout_review')
                : t('closeout_open');
        sections.push(`
            <section class="state-group">
                <h3>${escapeHtml(t('live_accounting_heading'))}</h3>
                <p>${escapeHtml(statusLabel)}</p>
                <ul>
                    <li>${escapeHtml(t('available'))}: ${escapeHtml(accounting.available_portions)}</li>
                    <li>${escapeHtml(t('planned_portions'))}: ${escapeHtml(accounting.planned_portions)}</li>
                    <li>${escapeHtml(t('pending_confirmation'))}: ${escapeHtml(accounting.pending_confirmation_portions)}</li>
                    <li>${escapeHtml(t('delivered'))}: ${escapeHtml(accounting.delivered_portions)}</li>
                    <li>${escapeHtml(t('safety_refused'))}: ${escapeHtml(accounting.safety_refused_portions)}</li>
                    <li>${escapeHtml(t('unplaced'))}: ${escapeHtml(accounting.unplaced_portions)}</li>
                    <li>${escapeHtml(t('unaccounted'))}: ${escapeHtml(accounting.unaccounted_portions)}</li>
                    <li>${escapeHtml(t('overaccounted'))}: ${escapeHtml(accounting.overaccounted_portions || 0)}</li>
                </ul>
                <p>${escapeHtml(t('closeout_notice'))}</p>
            </section>`);
    }

    for (const [heading, items, describe] of groups) {
        if (!items.length) continue;
        sections.push(`<section class="state-group"><h3>${escapeHtml(heading)}</h3><ul>${items.map(item => `<li>${escapeHtml(describe(item))}</li>`).join('')}</ul></section>`);
    }

    const dispatch = currentState.dispatch;
    if (dispatch && Object.keys(dispatch).length) {
        sections.push(`<section class="state-group"><h3>${escapeHtml(t('dispatch'))}</h3><p>${escapeHtml(dispatch.status || t('updated'))}${dispatch.driver_id ? ` · ${escapeHtml(t('driver'))} ${escapeHtml(dispatch.driver_id)}` : ''}</p></section>`);
    }

    const impact = currentState.impact;
    if (impact && (impact.meals_rescued || impact.portions_refused)) {
        sections.push(`<section class="state-group"><h3>${escapeHtml(t('impact'))}</h3><p>${escapeHtml(impact.meals_rescued || 0)} ${escapeHtml(t('meals_rescued'))} · ${escapeHtml(impact.portions_refused || 0)} ${escapeHtml(t('portions_refused'))}</p></section>`);
    }

    panel.innerHTML = sections.length
        ? sections.join('')
        : `<p class="empty-state">${escapeHtml(t('no_operational_data'))}</p>`;
}

function startEventPolling() {
    if (eventPollInterval) clearInterval(eventPollInterval);
    refreshEvents();
    eventPollInterval = setInterval(refreshEvents, 2500);
}

async function refreshEvents() {
    if (!currentSession) return;
    try {
        const data = await apiCall(`/events?session_id=${encodeURIComponent(currentSession)}&limit=30`);
        renderEvents((data.events || []).filter(item => item.type === 'tool_call'));
    } catch (error) {
        setStatus(`Could not load activity: ${error.message}`, true);
    }
}

function renderEvents(events) {
    const list = document.getElementById('activity-list');
    if (!events.length) {
        list.innerHTML = `<p class="empty-state">${escapeHtml(t('tool_activity_missing'))}</p>`;
        return;
    }
    list.innerHTML = events.slice().reverse().map(item => `
        <article class="activity-item">
            <div class="activity-title">${escapeHtml(item.tool || 'Tool')}</div>
            <div class="activity-detail">${escapeHtml(item.result_summary || item.input_summary || item.status || '')}</div>
            <time>${escapeHtml(new Date(item.timestamp).toLocaleTimeString(currentLanguage === 'ar' ? 'ar-SA' : 'en-US'))}</time>
        </article>`).join('');
}

async function refreshEvaluation() {
    if (!currentSession) return;
    try {
        const data = await apiCall(`/evaluate?session_id=${encodeURIComponent(currentSession)}`);
        const panel = document.getElementById('eval-score');
        if (panel && data.score > 0) {
            panel.innerHTML = `
                <div class="eval-total">${data.score}<span class="eval-max">/100</span></div>
                    <div class="eval-breakdown">
                        ${escapeHtml(t('safety'))} ${data.breakdown.safety_compliance}/40 &middot;
                        ${escapeHtml(t('efficiency'))} ${data.breakdown.efficiency}/30 &middot;
                        ${escapeHtml(t('speed'))} ${data.breakdown.speed}/20 &middot;
                        ${escapeHtml(t('notify'))} ${data.breakdown.notifications}/10
                </div>
                <div class="eval-label">${escapeHtml(data.label)}</div>
                ${data.guardrail_violations > 0
                    ? `<div class="eval-warning">⚠️ ${data.guardrail_violations} guardrail violation(s)</div>`
                    : ''}`;
        }
    } catch (e) { /* silent — evaluation is optional */ }
}

document.getElementById('command-form').addEventListener('submit', sendCommand);
document.getElementById('new-session').addEventListener('click', () => startNewSession());
document.getElementById('load-accounting-fixture').addEventListener(
    'click',
    () => startNewSession('portion-accounting')
);
document.getElementById('language-en').addEventListener('click', () => {
    setLanguage('en');
    refreshEvents();
});
document.getElementById('language-ar').addEventListener('click', () => {
    setLanguage('ar');
    refreshEvents();
});
document.getElementById('donor-id').addEventListener('input', event => {
    localStorage.setItem(DONOR_KEY, event.target.value.trim());
});
document.getElementById('command').addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        document.getElementById('command-form').requestSubmit();
    }
});
window.addEventListener('DOMContentLoaded', init);
