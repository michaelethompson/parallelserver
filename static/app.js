const daySelect = document.getElementById("day-select");
const displayTitle = document.getElementById("display-title");
const infoDate = document.getElementById("info-date");
const infoYear = document.getElementById("info-year");
const infoSeason = document.getElementById("info-season");
const infoRank = document.getElementById("info-rank");
const infoColors = document.getElementById("info-colors");
const gospelReference = document.getElementById("gospel-reference");
const gospelText = document.getElementById("gospel-text");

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

	const gospel = info.gospel || {};
	if (gospel.reference) {
		gospelReference.textContent = gospel.reference;
		gospelText.innerHTML = "";
		for (const translation of gospel.translations || []) {
			const section = document.createElement("div");
			section.className = "translation";
			section.innerHTML = translation.html || `<p>${translation.error}</p>`;
			gospelText.appendChild(section);
		}
	} else {
		gospelReference.textContent = "No Gospel reading found for this day.";
		gospelText.innerHTML = "";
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

(async function init() {
	const [_, currentInfo] = await Promise.all([loadUpcomingDays(), loadDay()]);
	if (currentInfo && currentInfo.date) {
		daySelect.value = currentInfo.date;
	}
})();
