#!/usr/bin/env python3
"""Local web server for calendar, lectionary, and Bible passage readings."""

import json
import os
from html import escape
from passage_lookup import parse_passages, passage_paragraphs, NT_BOOKS
from lectionary_catalog import catalog, selected_day
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import markdown as markdown_lib
import requests

from churchyear import (
	date_for_lookup,
	liturgical_day,
	lookup_reading,
	rcl_occasion,
	sunday_on_or_after,
)
from get_texts import (
	TRANSLATION_INFO,
	TRANSLATIONS,
)

STATIC_DIR = Path(__file__).parent / "static"
EXCLUDED_RANKS = {"Feria", "Weekday", "Holy Week"}
CONTENT_TYPES = {".html": "text/html", ".js": "application/javascript", ".css": "text/css"}


def upcoming_days(start, months=3):
	end = start + timedelta(days=months * 30)
	days = []
	day = start
	while day <= end:
		try:
			info = liturgical_day(day)
		except ValueError:
			day += timedelta(days=1)
			continue
		if day.weekday() == 6 or info["rank"] not in EXCLUDED_RANKS:
			days.append({"date": day.isoformat(), "display_title": info["display_title"]})
		day += timedelta(days=1)
	return days


def passage_markdown(reference_str, translation):
	selections = parse_passages(reference_str)
	paragraphs = passage_paragraphs(selections, translation)
	info = TRANSLATION_INFO[translation]
	heading = f"## {info['name']} — {escape(reference_str)}"
	body = heading + "\n\n" + "\n\n".join(paragraphs)
	copyright_line = f"<p class=\"copyright\">{info['copyright']}</p>"
	return body, copyright_line


def passage_translation(reference_str, translation):
	info = TRANSLATION_INFO[translation]
	result = {"translation": translation, "name": info["name"], "copyright": info["copyright"]}
	try:
		text, copyright_line = passage_markdown(reference_str, translation)
		result["markdown"] = text
		result["html"] = markdown_lib.markdown(text) + copyright_line
	except (ValueError, requests.RequestException) as error:
		result["error"] = str(error)
	return result


def reading_summary(cycle, occasion):
	"""Return the reference (and, for the OT, track availability) for each reading type."""
	readings = {}
	gospel_reference = lookup_reading(cycle, occasion, "gospel")
	if gospel_reference:
		readings["gospel"] = {"reference": gospel_reference}
	epistle_reference = lookup_reading(cycle, occasion, "epistle")
	if epistle_reference:
		readings["epistle"] = {"reference": epistle_reference}
	if occasion and occasion.startswith("proper-"):
		readings["ot"] = {
			"tracks": True,
			"track1": lookup_reading(cycle, occasion, "ot-track1"),
			"track2": lookup_reading(cycle, occasion, "ot-track2"),
		}
	else:
		ot_reference = lookup_reading(cycle, occasion, "ot")
		if ot_reference:
			readings["ot"] = {"tracks": False, "reference": ot_reference}
	return readings


def day_payload(day):
	lookup_day = date_for_lookup(day)
	info = liturgical_day(lookup_day)
	cycle, occasion = rcl_occasion(info, lookup_day) or (None, None)
	info["occasion"] = occasion
	info["readings"] = reading_summary(cycle, occasion) if occasion else {}
	return info


def text_payload(day, reading, track):
	lookup_day = date_for_lookup(day)
	info = liturgical_day(lookup_day)
	cycle, occasion = rcl_occasion(info, lookup_day) or (None, None)
	reading_type = reading
	if reading == "ot" and occasion and occasion.startswith("proper-"):
		reading_type = "ot-track2" if track == "2" else "ot-track1"
	reference = lookup_reading(cycle, occasion, reading_type)
	if not reference:
		return {"reference": None, "translations": []}
	return reference_payload(reference)


def reference_payload(reference):
	selections = parse_passages(reference)
	translations_to_fetch = [t for t in TRANSLATIONS if t != "NTFE" or all(s[0] in NT_BOOKS for s in selections)]
	with ThreadPoolExecutor(max_workers=len(translations_to_fetch)) as executor:
		translations = list(executor.map(lambda t: passage_translation(reference, t), translations_to_fetch))
	return {"reference": reference, "translations": translations}


def selection_payload(cycle, occasion):
	day = selected_day(cycle, occasion)
	return {"display_title": day["title"], "date": "—", "liturgical_year": {"year": cycle},
		"season": {"name": day["season"]}, "rank": "—", "colors": [],
		"occasion": occasion, "readings": reading_summary(cycle, occasion)}


class Handler(BaseHTTPRequestHandler):
	def _send_json(self, payload, status=200):
		body = json.dumps(payload).encode("utf-8")
		self.send_response(status)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.send_header("Access-Control-Allow-Origin", "*")  # allow embedding from an external site (e.g. WordPress)
		self.end_headers()
		self.wfile.write(body)

	def _serve_static(self, path):
		if path == "/":
			path = "/index.html"
		file_path = (STATIC_DIR / path.lstrip("/")).resolve()
		if STATIC_DIR.resolve() not in file_path.parents:
			self.send_error(403)
			return
		if not file_path.is_file():
			self.send_error(404)
			return
		content_type = CONTENT_TYPES.get(file_path.suffix, "application/octet-stream")
		body = file_path.read_bytes()
		self.send_response(200)
		self.send_header("Content-Type", content_type)
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def do_GET(self):
		parsed = urlparse(self.path)
		if parsed.path in ("/api/catalog", "/api/selection", "/api/passage"):
			params = parse_qs(parsed.query)
			try:
				cycle = params.get("cycle", ["A"])[0]
				occasion = params.get("occasion", [""])[0]
				if parsed.path == "/api/catalog":
					payload = {"days": catalog(cycle)}
				elif parsed.path == "/api/selection":
					payload = selection_payload(cycle, occasion)
				else:
					payload = reference_payload(params.get("reference", [""])[0])
				self._send_json(payload)
			except ValueError as error:
				self._send_json({"error": str(error)}, status=400)
			return
		if parsed.path == "/api/day":
			params = parse_qs(parsed.query)
			date_str = params.get("date", [None])[0]
			try:
				day = date.fromisoformat(date_str) if date_str else sunday_on_or_after(date.today())
				self._send_json(day_payload(day))
			except ValueError as error:
				self._send_json({"error": str(error)}, status=400)
			return
		if parsed.path == "/api/upcoming":
			self._send_json({"days": upcoming_days(date.today())})
			return
		if parsed.path == "/api/text":
			params = parse_qs(parsed.query)
			date_str = params.get("date", [None])[0]
			reading = params.get("reading", ["gospel"])[0]
			track = params.get("track", [None])[0]
			try:
				day = date.fromisoformat(date_str) if date_str else sunday_on_or_after(date.today())
				if "cycle" in params:
					cycle = params["cycle"][0]
					occasion = params.get("occasion", [""])[0]
					selected_day(cycle, occasion)
					kind = f"ot-track{track or '1'}" if reading == "ot" and occasion.startswith("proper-") else reading
					reference = lookup_reading(cycle, occasion, kind)
					self._send_json(reference_payload(reference) if reference else {"reference": None, "translations": []})
				else:
					self._send_json(text_payload(day, reading, track))
			except ValueError as error:
				self._send_json({"error": str(error)}, status=400)
			return
		self._serve_static(parsed.path)

	def log_message(self, format, *args):
		pass  # silence default per-request stderr logging


def main():
	host = os.environ.get("CHURCHYEAR_HOST", "0.0.0.0")
	port = int(os.environ.get("CHURCHYEAR_PORT", "8000"))
	server = ThreadingHTTPServer((host, port), Handler)
	display_host = "127.0.0.1" if host == "0.0.0.0" else host
	print(f"Serving on http://{display_host}:{port}")
	server.serve_forever()


if __name__ == "__main__":
	main()
