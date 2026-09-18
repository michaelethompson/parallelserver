#!/usr/bin/env python3

import argparse
import calendar
import json
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

import requests

from get_texts import (
	TRANSLATIONS,
	PassageRequest,
	extract_range_paragraphs,
	fetch_page,
	format_result,
	parse_reference,
	passage_url,
)

DB_PATH = Path(__file__).parent / "lectionary.db"

FIXED_OCCASIONS = {
	"The Epiphany": "epiphany",
	"The Holy Name of Our Lord Jesus Christ": "holy-name",
	"The Presentation of Our Lord Jesus Christ in the Temple": "presentation",
	"The Annunciation of Our Lord Jesus Christ": "annunciation",
	"The Transfiguration of Our Lord Jesus Christ": "transfiguration",
	"All Saints' Day": "all-saints",
	"Christmas Eve": "christmas-eve",
	"Christmas Day": "christmas-day",
	"Ash Wednesday": "ash-wednesday",
	"Maundy Thursday": "maundy-thursday",
	"Good Friday": "good-friday",
	"Easter Day": "easter-day",
	"Ascension Day": "ascension-day",
	"The Day of Pentecost": "pentecost",
	"Trinity Sunday": "trinity-sunday",
	"The Sunday of the Passion: Palm Sunday": "palm-sunday",
}


ORDINALS = {
	1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth",
	6: "Sixth", 7: "Seventh", 8: "Eighth", 9: "Ninth", 10: "Tenth",
	11: "Eleventh", 12: "Twelfth", 13: "Thirteenth", 14: "Fourteenth",
	15: "Fifteenth", 16: "Sixteenth", 17: "Seventeenth", 18: "Eighteenth",
	19: "Nineteenth", 20: "Twentieth", 21: "Twenty-First",
	22: "Twenty-Second", 23: "Twenty-Third", 24: "Twenty-Fourth",
	25: "Twenty-Fifth", 26: "Twenty-Sixth", 27: "Twenty-Seventh",
	28: "Twenty-Eighth", 29: "Twenty-Ninth",
}

FIXED = {
	"01-01": ("The Holy Name of Our Lord Jesus Christ", "Principal Feast", "Principal Feast", ["White"]),
	"01-06": ("The Epiphany", "Principal Feast", "Principal Feast", ["White"]),
	"01-18": ("The Confession of Saint Peter the Apostle", "Holy Day", "Holy Day", ["White"]),
	"01-25": ("The Conversion of Saint Paul the Apostle", "Holy Day", "Holy Day", ["White"]),
	"02-02": ("The Presentation of Our Lord Jesus Christ in the Temple", "Feast of Our Lord", "Feast of Our Lord", ["White"]),
	"02-24": ("Saint Matthias the Apostle", "Holy Day", "Holy Day", ["Red"]),
	"03-19": ("Saint Joseph", "Holy Day", "Holy Day", ["White"]),
	"03-25": ("The Annunciation of Our Lord Jesus Christ", "Feast of Our Lord", "Feast of Our Lord", ["White"]),
	"04-25": ("Saint Mark the Evangelist", "Holy Day", "Holy Day", ["Red"]),
	"05-01": ("Saint Philip and Saint James, Apostles", "Holy Day", "Holy Day", ["Red"]),
	"05-31": ("The Visitation of the Blessed Virgin Mary", "Holy Day", "Holy Day", ["White"]),
	"06-11": ("Saint Barnabas the Apostle", "Holy Day", "Holy Day", ["Red"]),
	"06-24": ("The Nativity of Saint John the Baptist", "Holy Day", "Holy Day", ["White"]),
	"06-29": ("Saint Peter and Saint Paul, Apostles", "Holy Day", "Holy Day", ["Red"]),
	"07-22": ("Saint Mary Magdalene", "Holy Day", "Holy Day", ["White"]),
	"07-25": ("Saint James the Apostle", "Holy Day", "Holy Day", ["Red"]),
	"08-06": ("The Transfiguration of Our Lord Jesus Christ", "Feast of Our Lord", "Feast of Our Lord", ["White"]),
	"08-15": ("Saint Mary the Virgin", "Holy Day", "Holy Day", ["White"]),
	"08-24": ("Saint Bartholomew the Apostle", "Holy Day", "Holy Day", ["Red"]),
	"09-14": ("Holy Cross Day", "Feast of Our Lord", "Feast of Our Lord", ["Red"]),
	"09-21": ("Saint Matthew, Apostle and Evangelist", "Holy Day", "Holy Day", ["Red"]),
	"09-29": ("Saint Michael and All Angels", "Holy Day", "Holy Day", ["White"]),
	"10-18": ("Saint Luke the Evangelist", "Holy Day", "Holy Day", ["Red"]),
	"10-23": ("Saint James of Jerusalem", "Holy Day", "Holy Day", ["White"]),
	"10-28": ("Saint Simon and Saint Jude, Apostles", "Holy Day", "Holy Day", ["Red"]),
	"11-01": ("All Saints' Day", "Principal Feast", "Principal Feast", ["White"]),
	"11-30": ("Saint Andrew the Apostle", "Holy Day", "Holy Day", ["Red"]),
	"12-21": ("Saint Thomas the Apostle", "Holy Day", "Holy Day", ["Red"]),
	"12-24": ("Christmas Eve", "Principal Feast", "Vigil", ["White"]),
	"12-25": ("Christmas Day", "Principal Feast", "Principal Feast", ["White"]),
	"12-26": ("Saint Stephen, Deacon and Martyr", "Holy Day", "Holy Day", ["Red"]),
	"12-27": ("Saint John, Apostle and Evangelist", "Holy Day", "Holy Day", ["White"]),
	"12-28": ("The Holy Innocents", "Holy Day", "Holy Day", ["Red"]),
}


def sunday_on_or_after(day):
	return day + timedelta(days=(7 - (day.weekday() + 1) % 7) % 7)


def sunday_on_or_before(day):
	return day - timedelta(days=(day.weekday() + 1) % 7)


def closest_sunday(day):
	previous = sunday_on_or_before(day)
	following = sunday_on_or_after(day)
	return previous if (day - previous) < (following - day) else following


def date_for_lookup(day):
	easter = easter_date(day.year)
	movable_dates = {
		easter - timedelta(days=46), easter - timedelta(days=7),
		easter - timedelta(days=6), easter - timedelta(days=5),
		easter - timedelta(days=4),
		easter - timedelta(days=3), easter - timedelta(days=2),
		easter - timedelta(days=1), easter, easter + timedelta(days=39),
		easter + timedelta(days=49), easter + timedelta(days=56),
	}
	return day if day.strftime("%m-%d") in FIXED or day in movable_dates else closest_sunday(day)


def easter_date(year):
	return date(*calendar.monthrange(year, 3)[:0],) if False else _easter(year)


def _easter(year):
	a = year % 19
	b, c = divmod(year, 100)
	d, e = divmod(b, 4)
	f = (b + 8) // 25
	g = (b - f + 1) // 3
	h = (19 * a + b - d - g + 15) % 30
	i, k = divmod(c, 4)
	l = (32 + 2 * e + 2 * i - h - k) % 7
	m = (a + 11 * h + 22 * l) // 451
	month = (h + l - 7 * m + 114) // 31
	day = (h + l - 7 * m + 114) % 31 + 1
	return date(year, month, day)


def advent_start(year):
	return sunday_on_or_after(date(year, 11, 27))


def season(day):
	easter = easter_date(day.year)
	ash, palm = easter - timedelta(days=46), easter - timedelta(days=7)
	pentecost = easter + timedelta(days=49)
	if (day.month == 12 and day.day >= 25) or (day.month == 1 and day.day <= 5):
		return "Christmas"
	if date(day.year, 1, 6) <= day < ash:
		return "Epiphany"
	if ash <= day < palm:
		return "Lent"
	if palm <= day < easter:
		return "Holy Week"
	if easter <= day < pentecost:
		return "Easter"
	if pentecost <= day < advent_start(day.year):
		return "Season after Pentecost"
	return "Advent"


def result(day, title, observance_type="Day", rank="Feria", colors=None,
		   season_name=None, week=None, proper=None):
	return {
		"date": day.isoformat(), "liturgical_year": {"year": ["C", "A", "B"][(day.year + (day >= advent_start(day.year))) % 3]},
		"season": {"name": season_name or season(day), "week": week},
		"proper": None if proper is None else {"number": proper},
		"observance": {"title": title, "type": observance_type}, "rank": rank,
		"colors": colors if colors is not None else {"Advent": ["Purple", "Blue"], "Christmas": ["White"], "Epiphany": ["Green"], "Lent": ["Purple"], "Holy Week": ["Red"], "Easter": ["White"], "Pentecost": ["Red"], "Season after Pentecost": ["Green"]}.get(season_name or season(day), []),
		"display_title": title if proper is None else f"Proper {proper}, {title}",
	}


def liturgical_day(day):
	easter = easter_date(day.year)
	ash, palm = easter - timedelta(days=46), easter - timedelta(days=7)
	pentecost, first_advent = easter + timedelta(days=49), advent_start(day.year)
	movable = {
		ash: ("Lent", "Ash Wednesday", "Principal Fast", "Principal Fast", ["Purple"]),
		palm: ("Holy Week", "The Sunday of the Passion: Palm Sunday", "Sunday", "Sunday", ["Red"]),
		easter - timedelta(days=3): ("Holy Week", "Maundy Thursday", "Holy Day", "Holy Day", ["White"]),
		easter - timedelta(days=2): ("Holy Week", "Good Friday", "Principal Fast", "Principal Fast", []),
		easter - timedelta(days=1): ("Holy Week", "Holy Saturday", "Principal Fast", "Principal Fast", []),
		easter: ("Easter", "Easter Day", "Principal Feast", "Principal Feast", ["White"]),
		easter + timedelta(days=39): ("Easter", "Ascension Day", "Principal Feast", "Principal Feast", ["White"]),
		pentecost: ("Pentecost", "The Day of Pentecost", "Principal Feast", "Principal Feast", ["Red"]),
		easter + timedelta(days=56): ("Season after Pentecost", "Trinity Sunday", "Principal Feast", "Principal Feast", ["White"]),
	}
	if day in movable:
		s, title, rank, typ, colors = movable[day]
		return result(day, title, typ, rank, colors, s)
	if palm < day < easter - timedelta(days=3):
		return result(day, f"{day.strftime('%A')} in Holy Week", "Holy Week", "Holy Week", ["Red"], "Holy Week")
	if day.strftime("%m-%d") in FIXED:
		title, rank, typ, colors = FIXED[day.strftime("%m-%d")]
		return result(day, title, typ, rank, colors)
	if day >= first_advent:
		week = (day - first_advent).days // 7 + 1
		title = f"The {ORDINALS[week]} Sunday of Advent" if day.weekday() == 6 else f"{day.strftime('%A')} in the {ORDINALS[week]} Week of Advent"
		return result(day, title, "Sunday" if day.weekday() == 6 else "Weekday", "Sunday" if day.weekday() == 6 else "Feria", season_name="Advent", week=week)
	if day.month == 1 and day.day <= 5 and day.weekday() == 6:
		christmas = date(day.year - 1, 12, 25)
		first_sunday = sunday_on_or_after(christmas + timedelta(days=1))
		week = (day - first_sunday).days // 7 + 1
		return result(day, f"The {ORDINALS[week]} Sunday after Christmas Day", "Sunday", "Sunday", season_name="Christmas", week=week)
	if day > pentecost and day < first_advent and day.weekday() == 6:
		week = (day - pentecost).days // 7
		proper_one = sunday_on_or_after(date(day.year, 5, 8))
		proper = (day - proper_one).days // 7 + 1
		last = first_advent - timedelta(days=7)
		title = "The Last Sunday after Pentecost: Christ the King" if day == last else f"The {ORDINALS[week]} Sunday after Pentecost"
		return result(day, title, "Sunday", "Sunday", ["White"] if day == last else ["Green"], "Season after Pentecost", week, proper)
	if day >= easter and day < pentecost and day.weekday() == 6:
		week = (day - easter).days // 7 + 1
		return result(day, f"The {ORDINALS[week]} Sunday of Easter", "Sunday", "Sunday", season_name="Easter", week=week)
	if day >= ash and day < palm and day.weekday() == 6:
		week = max(1, (day - sunday_on_or_after(ash + timedelta(days=1))).days // 7 + 1)
		return result(day, f"The {ORDINALS[week]} Sunday in Lent", "Sunday", "Sunday", season_name="Lent", week=week)
	if day > date(day.year, 1, 6) and day < ash and day.weekday() == 6:
		first = sunday_on_or_after(date(day.year, 1, 7))
		week = max(1, (day - first).days // 7 + 1)
		title = "The First Sunday after the Epiphany: The Baptism of Our Lord" if day == first else f"The {ORDINALS[week]} Sunday after the Epiphany"
		return result(day, title, "Sunday", "Sunday", ["White"] if day == first else ["Green"], "Epiphany", week)
	raise ValueError(f"Unable to classify date {day.isoformat()}")


def last_epiphany_sunday(year):
	ask = easter_date(year) - timedelta(days=46)
	return sunday_on_or_before(ash - timedelta(days=1))


def rcl_occasion(info, lookup_day):
	"""Return (cycle, occasion) identifying the RCL readings for this day, or None."""
	cycle = info["liturgical_year"]["year"]
	title = info["observance"]["title"]
	season_name = info["season"]["name"]
	week = info["season"]["week"]
	proper = info["proper"]["number"] if info["proper"] else None

	if title in FIXED_OCCASIONS:
		return cycle, FIXED_OCCASIONS[title]
	if proper is not None:
		return cycle, f"proper-{proper}"
	if week is None:
		return None
	if season_name == "Advent":
		return cycle, f"advent-{week}"
	if season_name == "Christmas" and "Sunday after Christmas" in title:
		return cycle, f"christmas-{week}"
	if season_name == "Epiphany":
		if week == 1:
			return cycle, "baptism-of-the-lord"
		if lookup_day == last_epiphany_sunday(lookup_day.year):
			return cycle, "last-epiphany"
		return cycle, f"epiphany-{week}"
	if season_name == "Lent":
		return cycle, f"lent-{week}"
	if season_name == "Easter":
		return cycle, f"easter-{week}"
	return None


def lookup_reading(cycle, occasion, reading_type="gospel"):
	if occasion is None or not DB_PATH.exists():
		return None
	connection = sqlite3.connect(DB_PATH)
	try:
		row = connection.execute(
			"SELECT reference FROM readings WHERE cycle = ? AND occasion = ? AND reading_type = ?",
			(cycle, occasion, reading_type),
		).fetchone()
	finally:
		connection.close()
	return row[0] if row else None


def print_gospel_text(reference_str, translations):
	try:
		reference = parse_reference(reference_str)
	except ValueError as error:
		print(f"Could not fetch '{reference_str}': {error}", file=sys.stderr)
		return
	for translation in translations:
		try:
			paragraphs = []
			for verse_range_request in reference.ranges:
				range_reference = PassageRequest(reference.book, reference.chapter, (verse_range_request,))
				paragraphs.extend(extract_range_paragraphs(
					fetch_page(passage_url(range_reference, translation)),
					range_reference, verse_range_request, translation,
				))
			print(format_result(reference, translation, paragraphs))
			print()
		except (requests.RequestException, ValueError) as error:
			print(f"## {translation} — unavailable\n\n{error}\n")


def main():
	parser = argparse.ArgumentParser(description="Look up the liturgical day and its RCL Gospel reading.")
	parser.add_argument("date", help="Date in YYYY-MM-DD format")
	parser.add_argument("--text", action="store_true", help="Also fetch and print the Gospel text via get_texts.py")
	parser.add_argument("--translations", nargs="+", choices=TRANSLATIONS, default=TRANSLATIONS)
	args = parser.parse_args()
	try:
		day = date.fromisoformat(args.date)
		lookup_day = date_for_lookup(day)
		info = liturgical_day(lookup_day)
		cycle, occasion = rcl_occasion(info, lookup_day) or (None, None)
		gospel_reference = lookup_reading(cycle, occasion)
		info["gospel"] = {"occasion": occasion, "reference": gospel_reference}
		print(json.dumps(info, indent=2))
		if args.text:
			if gospel_reference:
				print_gospel_text(gospel_reference, args.translations)
			else:
				print("No Gospel reading found for this day.", file=sys.stderr)
	except ValueError as error:
		print(error, file=sys.stderr)
		sys.exit(1)


if __name__ == "__main__":
	main()