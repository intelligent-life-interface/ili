// project-goal.js — Projektziele (OKR-light) mit KI-Vorschlag
// Inline-Editor für Ziel/Kriterien/Hindernis, Übernehmen-Button für AI-Vorschläge
// Klassik-Script, globaler Scope mit project-*.js, Ladereihenfolge in project.html beachten

let goalEditorOpen = false;

// i18n lookup (html/i18n/de.js, keys proj.goal.*); falls back to the German default
function _gt(key, fallback) {
    return (window.I18N && window.I18N[key]) || fallback;
}

function _projGoalHtml() {
    const entry = projHeadEntry || {};
    const goal = (entry.goal || '').trim();
    const goalSrc = entry.goal_src || '';
    const criteria = entry.goal_criteria || [];
    const obstacle = entry.goal_obstacle || '';
    const updated = entry.goal_updated || '';


    // Zielzeile mit Optional-Badge (AI) + Bearbeit-Knopf
    const aiBadge = goalSrc === 'ai'
        ? `<span class="ph-badge" style="background:#3fb95033;border:1px solid #3fb950;color:#3fb950"
                   title="KI-Vorschlag — mit Übernehmen-Knopf bestätigen oder manuell ändern">${_gt('proj.goal.ai.badge', '🤖 Vorschlag')}</span>`
        : '';
    // Importance of the goal itself; "none" = deliberately no goal for this project
    const importance = entry.goal_importance || '';
    const noGoal = importance === 'none';
    const impSelect = `<select class="ph-goal-imp" title="${_gt('proj.goal.importance', 'Wichtigkeit des Ziels')}"
                               onchange="setGoalImportance(this.value)">${GoalImportance.optionsHtml(importance)}</select>`;
    let goalLine;
    if (noGoal) {
        goalLine = `<div class="ph-goal-headline ph-goal-none">${_gt('proj.goal.none', '🚫 Bewusst kein Ziel')}
                        ${goal ? `<span class="ph-goal-none-text">${escHtmlRel(goal)}</span>` : ''}</div>`;
    } else {
        goalLine = goal
            ? `<div class="ph-goal-headline">${escHtmlRel(goal)} ${aiBadge}</div>`
            : `<div class="ph-goal-headline ph-empty">${_gt('proj.goal.empty', 'Kein Ziel')}</div>`;
    }
    goalLine = `<div class="ph-goal-row">${goalLine}${impSelect}</div>`;

    // Kriterien-Block (max 3, angehakt = in goal_criteria[i].done, Wichtigkeit = .importance)
    let criteriasHtml = '';
    if (criteria.length > 0 && !noGoal) {
        const critLines = criteria.map((c, i) => {
            const checked = c.done ? 'checked' : '';
            const imp = c.importance || '';
            return `<div class="ph-goal-crit-row${imp === 'none' || imp === 'low' ? ' ph-crit-dim' : ''}">
                <label class="ph-goal-criterion">
                    <input type="checkbox" ${checked} onchange="toggleCriteriaDone(${i})">
                    <span>${escHtmlRel(c.text || '')}</span>
                </label>
                <select class="ph-goal-imp" title="${_gt('proj.goal.crit.importance', 'Wichtigkeit dieses Kriteriums')}"
                        onchange="setCriterionImportance(${i}, this.value)">${GoalImportance.optionsHtml(imp)}</select>
            </div>`;
        }).join('');
        criteriasHtml = `<div class="ph-goal-criteria">${critLines}</div>`;
    }

    // Hindernis (optional, nur wenn gesetzt)
    const obstacleHtml = obstacle
        ? `<div class="ph-goal-obstacle"><strong>Hindernis:</strong> ${escHtmlRel(obstacle)}</div>`
        : '';

    // Datum + Status-Zeile
    const metaLine = updated
        ? `<div class="ph-goal-meta">🕐 ${escHtmlRel(updated)} ${goalSrc === 'ai' ? '(Vorschlag)' : '(gesetzt)'}</div>`
        : '';

    // Action-Knöpfe
    const editBtn = `<button class="ph-btn" onclick="openProjGoalEditor()">${_gt('proj.goal.edit', '✏️ Bearbeiten')}</button>`;
    const acceptBtn = goalSrc === 'ai' && goal && !noGoal
        ? `<button class="ph-btn" onclick="acceptProjGoal()">${_gt('proj.goal.accept', '✅ Übernehmen')}</button>`
        : '';
    const actionsHtml = `<div class="ph-goal-actions">${editBtn} ${acceptBtn}</div>`;

    return `<div class="ph-section ph-goal">
        <span class="ph-section-label">${_gt('proj.goal.title', '🎯 Projektziel')}</span>
        ${goalLine}
        ${criteriasHtml}
        ${obstacleHtml}
        ${metaLine}
        ${actionsHtml}
    </div>`;
}

function openProjGoalEditor() {
    const entry = projHeadEntry || {};
    goalEditorOpen = true;

    const goal = entry.goal || '';
    const criteria = entry.goal_criteria || [];
    const obstacle = entry.goal_obstacle || '';

    // Kriterien-Inputs (max 3)
    const critInputs = [0, 1, 2].map(i => {
        const text = criteria[i]?.text || '';
        return `<input type="text" class="ph-goal-input" maxlength="120"
                       placeholder="Kriterium ${i+1} (optional)"
                       value="${escHtmlRel(text)}">`;
    }).join('');

    const html = `<div class="ph-goal-editor">
        <textarea class="ph-goal-input" placeholder="${_gt('proj.goal.label', 'Ziel (Annäherungsformulierung, ≤160 Zeichen)')}"
                  maxlength="160">${escHtmlRel(goal)}</textarea>
        <div class="ph-goal-criteria-editor">
            <label class="ph-goal-label">${_gt('proj.goal.criteria', 'Messbare Kriterien (1–3):')}</label>
            ${critInputs}
        </div>
        <textarea class="ph-goal-input" placeholder="${_gt('proj.goal.obstacle', 'Grösstes Hindernis + Plan (optional, ≤160 Zeichen)')}"
                  maxlength="160">${escHtmlRel(obstacle)}</textarea>
        <div class="ph-goal-actions">
            <button class="ph-btn" onclick="saveProjGoal()">${_gt('proj.goal.save', '💾 Speichern')}</button>
            <button class="ph-btn" onclick="cancelProjGoalEditor()">${_gt('proj.goal.cancel', '✖ Abbrechen')}</button>
        </div>
    </div>`;

    const goalDiv = document.querySelector('.ph-goal');
    if (goalDiv) {
        goalDiv.innerHTML = `<span class="ph-section-label">${_gt('proj.goal.title', '🎯 Projektziel')}</span>${html}`;
    }
}

function saveProjGoal() {
    const inputs = document.querySelectorAll('.ph-goal-editor textarea, .ph-goal-criteria-editor input');
    if (inputs.length < 4) return;

    const goal = inputs[0].value.trim();
    const crit1 = inputs[1].value.trim();
    const crit2 = inputs[2].value.trim();
    const crit3 = inputs[3].value.trim();
    const obstacle = inputs[4]?.value.trim() || '';

    // Keep done/importance of criteria whose text did not change (editing used to reset them)
    const previous = (projHeadEntry && projHeadEntry.goal_criteria) || [];
    const criteria = [crit1, crit2, crit3]
        .filter(c => c)
        .map(text => {
            const old = previous.find(p => (p.text || '').trim() === text);
            const crit = { text, done: !!(old && old.done) };
            if (old && old.importance) crit.importance = old.importance;
            return crit;
        });

    const data = {
        goal: goal || '',
        goal_criteria: criteria,
        goal_obstacle: obstacle,
        goal_src: 'user',    // Handänderung setzt immer user-Quelle
        goal_updated: new Date().toISOString().slice(0, 10)
    };

    API.patchBoard(BOARD_ID, data)
        .then(res => {
            if (res?.entry) projHeadEntry = res.entry;
            goalEditorOpen = false;
            renderProjectHead();
            setSaveStatus('✅ Ziel gespeichert', 'ok');
            setTimeout(() => setSaveStatus('', ''), 2000);
            console.log('[Project] Ziel gespeichert:', JSON.stringify(data));
        })
        .catch(e => {
            console.error('[Project] Ziel-Fehler:', e);
            setSaveStatus('❌ ' + e.message, 'err');
        });
}

function cancelProjGoalEditor() {
    goalEditorOpen = false;
    renderProjectHead();
}

function toggleCriteriaDone(idx) {
    const entry = projHeadEntry || {};
    const criteria = (entry.goal_criteria || []).map(c => ({ ...c }));
    if (criteria[idx]) {
        criteria[idx].done = !criteria[idx].done;
    }

    const data = { goal_criteria: criteria };
    API.patchBoard(BOARD_ID, data)
        .then(res => {
            if (res?.entry) projHeadEntry = res.entry;
            renderProjectHead();
            console.log('[Project] Kriterium ' + idx + ' aktualisiert');
        })
        .catch(e => console.error('[Project] Kriterium-Fehler:', e));
}

function acceptProjGoal() {
    const entry = projHeadEntry || {};
    const data = {
        goal_src: 'user',    // Bestätigung setzt user-Quelle
        goal_updated: new Date().toISOString().slice(0, 10)
    };

    API.patchBoard(BOARD_ID, data)
        .then(res => {
            if (res?.entry) projHeadEntry = res.entry;
            renderProjectHead();
            setSaveStatus('✅ Ziel übernommen', 'ok');
            setTimeout(() => setSaveStatus('', ''), 2000);
            console.log('[Project] KI-Vorschlag übernommen');
        })
        .catch(e => {
            console.error('[Project] Annahme-Fehler:', e);
            setSaveStatus('❌ ' + e.message, 'err');
        });
}

// Importance of the goal itself. Does NOT touch goal_src: rating an AI proposal
// "Kein Ziel" rejects it (the goal suggester skips boards with goal_importance=none).
function setGoalImportance(value) {
    API.patchBoard(BOARD_ID, { goal_importance: value || '' })
        .then(res => {
            if (res?.entry) projHeadEntry = res.entry;
            renderProjectHead();
            setSaveStatus('✅ ' + _gt('proj.goal.imp.saved', 'Wichtigkeit gespeichert'), 'ok');
            setTimeout(() => setSaveStatus('', ''), 2000);
            console.log('[Project] goal_importance =', value || '(nicht bewertet)');
        })
        .catch(e => {
            console.error('[Project] goal_importance-Fehler:', e);
            setSaveStatus('❌ ' + e.message, 'err');
        });
}

// Importance per criterion. Rating criteria is a hand change → goal_src=user, otherwise
// the AI suggester would regenerate the criteria and silently drop the ratings.
function setCriterionImportance(idx, value) {
    const criteria = ((projHeadEntry || {}).goal_criteria || []).map(c => ({ ...c }));
    if (!criteria[idx]) return;
    if (value) criteria[idx].importance = value;
    else delete criteria[idx].importance;

    API.patchBoard(BOARD_ID, { goal_criteria: criteria, goal_src: 'user' })
        .then(res => {
            if (res?.entry) projHeadEntry = res.entry;
            renderProjectHead();
            console.log('[Project] Kriterium ' + idx + ' importance =', value || '(nicht bewertet)');
        })
        .catch(e => {
            console.error('[Project] Kriterium-importance-Fehler:', e);
            setSaveStatus('❌ ' + e.message, 'err');
        });
}
