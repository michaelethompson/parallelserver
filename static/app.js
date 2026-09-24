const daySelect = document.getElementById("day-select");
const displayTitle = document.getElementById("display-title");
const infoDate = document.getElementById("info-date");
const infoYear = document.getElementById("info-year");
const infoSeason = document.getElementById("info-season");
const infoRank = document.getElementById("info-rank");
const infoColors = document.getElementById("info-colors");
const trackFieldset = document.getElementById("track-fieldset");
const readingReference = document.getElementById("reading-reference");
const readingText = document.getElementById("reading-text");

let currentReadings = {};

function selectedReadingType() {
	return document.querySelector('input[name="reading-type"]:checked').value;
}

function selectedTrack() {
	return document.querySelector('input[name="track"]:checked').value;
}

async function loadDay(dateStr) {
	const url = dateStr ? `/api/day?date=${dateStr}` : "/api/day";
	const response = await fetch(url);
	const info = await response.json();
	if (info.error) {
		displayTitle.textContent = `Error: ${info.error}`;
		return info;
	}
	renderInfo(info);
	return info;
}

function renderInfo(info) {
	displayTitle.textContent = info.display_title;
	infoDate.textContent = info.date;
	infoYear.textContent = `Year ${info.liturgical_year.year}`;
	infoSeason.textContent = info.season.name;
	infoRank.textContent = info.rank;
	infoColors.textContent = info.colors.join(", ");

	currentReadings = info.readings || {};
	loadReadingText();
}

function updateTrackVisibility() {
	const otReading = currentReadings.ot;
	const showTracks = selectedReadingType() === "ot" && otReading && otReading.tracks;
	trackFieldset.hidden = !showTracks;
}

async function loadReadingText() {
	updateTrackVisibility();
	const readingType = selectedReadingType();
	const reading = currentReadings[readingType];
	if (!reading) {
		readingReference.textContent = "No reading of this type for this day.";
		readingText.innerHTML = "";
		return;
	}
	if (readingType === "ot" && reading.tracks) {
		const track = selectedTrack();
		readingReference.textContent = track === "2" ? reading.track2 : reading.track1;
	} else {
		readingReference.textContent = reading.reference;
	}

	const params = new URLSearchParams({ date: daySelect.value, reading: readingType });
	if (readingType === "ot" && reading.tracks) {
		params.set("track", selectedTrack());
	}
	readingText.innerHTML = "<p>Loading…</p>";
	const response = await fetch(`/api/text?${params}`);
	const data = await response.json();
	readingText.innerHTML = "";
	for (const translation of data.translations || []) {
		const section = document.createElement("div");
		section.className = "translation";
		section.innerHTML = translation.html || `<p>${translation.error}</p>`;
		readingText.appendChild(section);
	}
}

async function loadUpcomingDays() {
	const response = await fetch("/api/upcoming");
	const { days } = await response.json();
	daySelect.innerHTML = "";
	for (const day of days) {
		const option = document.createElement("option");
		option.value = day.date;
		option.textContent = `${day.date} — ${day.display_title}`;
		daySelect.appendChild(option);
	}
	return days;
}

daySelect.addEventListener("change", () => loadDay(daySelect.value));
for (const input of document.querySelectorAll('input[name="reading-type"], input[name="track"]')) {
	input.addEventListener("change", loadReadingText);
}

(async function init() {
	const [_, currentInfo] = await Promise.all([loadUpcomingDays(), loadDay()]);
	if (currentInfo && currentInfo.date) {
		daySelect.value = currentInfo.date;
	}
})();

