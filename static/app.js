const $ = id => document.getElementById(id);
const mode = $('lookup-mode');
let currentReadings = {};
let days = [];
let generation = 0;
let textController;
const readingType = () => document.querySelector('input[name="reading-type"]:checked').value;
const track = () => document.querySelector('input[name="track"]:checked').value;

async function json(url, signal) {
    const response = await fetch(url, {signal});
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || 'Unable to load readings.');
    return data;
}
function reset() {
    generation++;
    textController?.abort();
    $('lookup-error').textContent = '';
    $('reading-text').replaceChildren();
    $('reading-reference').textContent = '';
    $('track-fieldset').hidden = true;
    currentReadings = {};
    return generation;
}
function renderInfo(info) {
    $('display-title').textContent = info.display_title;
    $('info-date').textContent = info.date;
    $('info-year').textContent = `Year ${info.liturgical_year.year}`;
    $('info-season').textContent = info.season.name;
    $('info-rank').textContent = info.rank;
    $('info-colors').textContent = info.colors.join(', ') || '—';
    currentReadings = info.readings || {};
}
async function loadInfo() {
    const id = reset();
    $('display-title').textContent = 'Loading…';
    const params = new URLSearchParams(mode.value === 'date' ? {date: $('day-select').value} : {cycle: $('cycle-select').value, occasion: $('occasion-select').value});
    try {
        const info = await json(`/api/${mode.value === 'date' ? 'day' : 'selection'}?${params}`);
        if (id !== generation) return;
        renderInfo(info);
        await loadText();
    } catch (error) {
        if (id === generation) {
            $('lookup-error').textContent = error.message;
            $('display-title').textContent = 'Unable to load selection';
        }
    }
}
async function loadText(reference) {
    textController?.abort();
    const controller = new AbortController();
    textController = controller;
    const id = generation;
    $('lookup-error').textContent = '';
    const reading = currentReadings[readingType()];
    const freeform = mode.value === 'passage';
    $('track-fieldset').hidden = freeform || !(readingType() === 'ot' && reading?.tracks);
    if (!freeform && !reading) {
        $('reading-reference').textContent = 'No reading of this type for this day.';
        $('reading-text').replaceChildren();
        return;
    }
    const params = new URLSearchParams();
    if (freeform) params.set('reference', reference);
    else {
        params.set('reading', readingType());
        params.set('track', track());
        if (mode.value === 'date') params.set('date', $('day-select').value);
        else {
            params.set('cycle', $('cycle-select').value);
            params.set('occasion', $('occasion-select').value);
        }
    }
    $('reading-reference').textContent = freeform ? reference : reading.tracks ? reading[`track${track()}`] : reading.reference;
    $('reading-text').textContent = 'Loading…';
    try {
        const data = await json(`/api/${freeform ? 'passage' : 'text'}?${params}`, controller.signal);
        if (id !== generation || controller.signal.aborted) return;
        $('reading-text').replaceChildren();
        for (const translation of data.translations || []) {
            const section = document.createElement('div');
            section.className = 'translation';
            if (translation.html) section.innerHTML = translation.html;
            else {
                const heading = document.createElement('h2');
                heading.textContent = translation.name;
                const error = document.createElement('p');
                error.textContent = translation.error;
                section.append(heading, error);
            }
            $('reading-text').append(section);
        }
    } catch (error) {
        if (id !== generation || controller.signal.aborted) return;
        $('reading-text').replaceChildren();
        $('lookup-error').textContent = error.message;
    }
}
function options(select, items) {
    select.replaceChildren(...items.map(([value, title]) => new Option(title, value)));
}
function populateDays() {
    options($('occasion-select'), days.filter(day => day.season === $('season-select').value).map(day => [day.occasion, day.title]));
}
async function loadCatalog() {
    const id = reset();
    const previousSeason = $('season-select').value;
    const previousOccasion = $('occasion-select').value;
    try {
        const data = await json(`/api/catalog?cycle=${$('cycle-select').value}`);
        if (id !== generation) return;
        days = data.days;
        const seasons = [...new Set(days.map(day => day.season))];
        options($('season-select'), seasons.map(season => [season, season]));
        if (seasons.includes(previousSeason)) $('season-select').value = previousSeason;
        populateDays();
        if (days.some(day => day.season === $('season-select').value && day.occasion === previousOccasion)) $('occasion-select').value = previousOccasion;
        await loadInfo();
    } catch (error) {
        if (id === generation) $('lookup-error').textContent = error.message;
    }
}
mode.addEventListener('change', () => {
    reset();
    for (const name of ['date', 'lectionary', 'passage']) $(`${name}-controls`).hidden = mode.value !== name;
    $('liturgical-info').hidden = mode.value === 'passage';
    $('reading-type-fieldset').hidden = mode.value === 'passage';
    if (mode.value === 'lectionary') loadCatalog();
    else if (mode.value === 'date') loadInfo();
});
$('cycle-select').addEventListener('change', loadCatalog);
$('season-select').addEventListener('change', () => { populateDays(); loadInfo(); });
$('occasion-select').addEventListener('change', loadInfo);
$('day-select').addEventListener('change', loadInfo);
$('passage-controls').addEventListener('submit', event => {
    event.preventDefault();
    reset();
    loadText($('passage-input').value.trim());
});
for (const input of document.querySelectorAll('input[name="reading-type"], input[name="track"]')) input.addEventListener('change', () => loadText());
(async () => {
    const id = generation;
    try {
        const [upcoming, info] = await Promise.all([json('/api/upcoming'), json('/api/day')]);
        options($('day-select'), upcoming.days.map(day => [day.date, `${day.date} — ${day.display_title}`]));
        $('day-select').value = info.date;
        if (!$('day-select').value && upcoming.days.length) $('day-select').selectedIndex = 0;
        if (id === generation) await loadInfo();
    } catch (error) {
        if (id === generation) $('lookup-error').textContent = error.message;
    }
})();
