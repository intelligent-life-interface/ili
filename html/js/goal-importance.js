// goal-importance.js — shared importance levels for project goals and goal criteria.
// Keys must match constants.GOAL_IMPORTANCE (backend validation); labels via i18n
// (html/i18n/de.js, keys goal.imp.*). Loaded before project-goal.js and index-render.js.
(function () {
    'use strict';

    var LEVELS = [
        { key: 'critical', emoji: '🔥', label: 'Kritisch',  rank: 0 },
        { key: 'high',     emoji: '⭐', label: 'Wichtig',   rank: 1 },
        { key: 'medium',   emoji: '🔹', label: 'Normal',    rank: 2 },
        { key: 'low',      emoji: '💤', label: 'Unwichtig', rank: 4 },
        { key: 'none',     emoji: '🚫', label: 'Kein Ziel', rank: 5 }
    ];
    // Not rated sorts between "Normal" and "Unwichtig" — no opinion is not "unimportant".
    var UNRATED_RANK = 3;

    function t(key, fallback) {
        return (window.I18N && window.I18N[key]) || fallback;
    }

    function get(key) {
        for (var i = 0; i < LEVELS.length; i++) {
            if (LEVELS[i].key === key) {
                var l = LEVELS[i];
                return { key: l.key, emoji: l.emoji, rank: l.rank, label: t('goal.imp.' + l.key, l.label) };
            }
        }
        return null;
    }

    function rank(key) {
        var l = get(key);
        return l ? l.rank : UNRATED_RANK;
    }

    function optionsHtml(selected) {
        var html = '<option value=""' + (selected ? '' : ' selected') + '>' +
            t('goal.imp.unset', '– nicht bewertet') + '</option>';
        LEVELS.forEach(function (l) {
            var lv = get(l.key);
            html += '<option value="' + lv.key + '"' + (selected === lv.key ? ' selected' : '') + '>' +
                lv.emoji + ' ' + lv.label + '</option>';
        });
        return html;
    }

    window.GoalImportance = { get: get, rank: rank, optionsHtml: optionsHtml };
})();
