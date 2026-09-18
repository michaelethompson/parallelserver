#!/usr/bin/env python3
"""Local web server that shows liturgical info and the Gospel reading for a chosen day."""

import json
import os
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
	TRANSLATIONS,
	PassageRequest,
	extract_range_paragraphs,
	fetch_page,
	format_result,
	parse_reference,
	passage_url,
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


def gospel_markdown(reference_str, translation):
	reference = parse_reference(reference_str)
	paragraphs = []
	for verse_range_request in reference.ranges:
		range_reference = PassageRequest(reference.book, reference.chapter, (verse_range_request,))
		paragraphs.extend(extract_range_paragraphs(
			fetch_page(passage_url(range_reference, translation)),
			range_reference, verse_range_request, translation,
		))
	return format_result(reference, translation, paragraphs)


def gospel_translation(reference_str, translation):
	result = {"translation": translation}
	try:
		text = gospel_markdown(reference_str, translation)
		result["markdown"] = text
		result["html"] = markdown_lib.markdown(text)
	except (ValueError, requests.RequestException) as error:
		result["error"] = str(error)
	return result


def day_payload(day):
	lookup_day = date_for_lookup(day)
	info = liturgical_day(lookup_day)
	cycle, occasion = rcl_occasion(info, lookup_day) or (None, None)
	gospel_reference = lookup_reading(cycle, occasion)
	info["gospel"] = {"occasion": occasion, "reference": gospel_reference}
	if gospel_reference:
		with ThreadPoolExecutor(max_workers=len(TRANSLATIONS)) as executor:
			translations = list(executor.map(
				lambda translation: gospel_translation(gospel_reference, translation), TRANSLATIONS,
			))
		info["gospel"]["translations"] = translations
	return info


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
