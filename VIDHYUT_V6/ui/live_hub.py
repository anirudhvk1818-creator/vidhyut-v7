"""Live sports, India ODI countdown and weather dashboard for VIDHYUT."""
import threading
from datetime import datetime, timezone, timedelta
try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    # India uses UTC+05:30 year-round; this fallback also works on
    # Windows systems where the IANA time-zone database is unavailable.
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")

import requests
from PyQt6.QtCore import QObject, QTimer, pyqtSignal, Qt, QPropertyAnimation
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QTabWidget, QTextBrowser, QLineEdit, QFrame,
                             QGraphicsOpacityEffect)
from services import scores_service as scores
from ui.cyber_fx import CyberBanner, CyberStrip

CYAN = "#3ce1f5"


class _Signals(QObject):
    loaded = pyqtSignal(str, str)
    panel_loaded = pyqtSignal(object, object)


class AnimatedFeedPanel(QWidget):
    """Feed panel with a hacker-style animated header (matrix rain, glitch label, radar)."""
    def __init__(self, heading, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(7)
        self.animator = CyberStrip(heading, self)
        self.browser = QTextBrowser(self)
        self.browser.setOpenExternalLinks(True)
        layout.addWidget(self.animator)
        layout.addWidget(self.browser, 1)


class LiveHub(QWidget):
    """Network work runs off the GUI thread; the dashboard remains responsive."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.signals = _Signals()
        self.signals.loaded.connect(self._show_result)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("◈  LIVE INTELLIGENCE GRID")
        title.setStyleSheet("color:#3ce1f5;font-size:18px;font-weight:700;letter-spacing:3px;")
        self.state = QLabel("● CONNECTING TO LIVE FEEDS")
        self.state.setStyleSheet("color:#75aebb;font-size:10px;letter-spacing:2px;")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.state)
        root.addLayout(header)

        self.visuals = CyberBanner(compact=False, parent=self)
        root.addWidget(self.visuals)

        self.odi = QLabel()
        self.odi.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.odi.setMinimumHeight(105)
        self.odi.setStyleSheet("QLabel{background:rgba(0,28,38,190);border:1px solid #3ce1f5;border-radius:8px;"
                               "color:#d8fbff;font-size:17px;font-weight:700;padding:14px;}")
        root.addWidget(self.odi)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setStyleSheet("QTabWidget::pane{border:1px solid rgba(60,225,245,110);background:rgba(2,9,14,190);}"
                                "QTabBar::tab{background:#06131b;color:#6f9ba5;padding:10px 22px;border:1px solid #17404a;}"
                                "QTabBar::tab:selected{color:#3ce1f5;border-bottom:2px solid #3ce1f5;background:#0b2630;}")
        root.addWidget(self.tabs, 1)

        self.cricket_view = self._view("CRICKET // LIVE SCORE FEED")
        self.football_view = self._view("FOOTBALL // PL · LA LIGA · UEFA · SAUDI")
        self.intl_view = self._view("INTERNATIONAL // CRICKET + FOOTBALL")
        self.weather_view = self._weather_page()
        self.tabs.addTab(self.cricket_view, "🏏  CRICKET")
        self.tabs.addTab(self.football_view, "⚽  FOOTBALL")
        self.tabs.addTab(self.intl_view, "🌍  INTERNATIONAL")
        self.tabs.addTab(self.weather_view, "🌦  WEATHER")

        foot = QHBoxLayout()
        self.feed_note = QLabel("CYBER-UPLINK ACTIVE  ·  🌍 INTERNATIONAL + CLUB  ·  IST  ·  AUTO REFRESH: 30 SEC")
        self.feed_note.setStyleSheet("color:#557f8b;font-size:9px;letter-spacing:2px;")
        refresh = QPushButton("↻  REFRESH NOW")
        refresh.clicked.connect(self.refresh_all)
        foot.addWidget(self.feed_note)
        foot.addStretch(1)
        foot.addWidget(refresh)
        root.addLayout(foot)

        self.count_timer = QTimer(self)
        self.count_timer.timeout.connect(self._countdown)
        self.count_timer.start(1000)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_all)
        self.refresh_timer.start(30000)
        self._countdown()
        self.refresh_all()

    def _view(self, heading):
        view = AnimatedFeedPanel(heading)
        view.browser.setHtml(self._html(f"<h2>{heading}</h2><p>Connecting to live data sources…</p>"))
        return view

    def _weather_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.city = QLineEdit("Patna")
        self.city.setPlaceholderText("Enter city, e.g. Patna")
        go = QPushButton("GET WEATHER")
        go.clicked.connect(self.refresh_weather)
        row.addWidget(QLabel("LOCATION"))
        row.addWidget(self.city, 1)
        row.addWidget(go)
        layout.addLayout(row)
        # Keep the inner feed panel separate from the outer weather tab QWidget.
        self.weather_feed_view = self._view("ATMOSPHERIC SENSOR // CURRENT CONDITIONS")
        layout.addWidget(self.weather_feed_view, 1)
        return page

    @staticmethod
    def _html(body):
        return ("<html><body style='background:#030b11;color:#cdeff6;font-family:Consolas,Segoe UI;padding:18px;'>"
                "<style>h2{color:#3ce1f5;letter-spacing:2px;font-size:17px}h3{color:#ffbd52}"
                ".match{border:1px solid #1b5965;background:#071923;padding:12px;margin:9px 0;border-radius:5px}"
                ".muted{color:#6e9aa5} .score{color:#fff;font-size:17px;font-weight:bold}</style>" + body + "</body></html>")

    def _countdown(self):
        # BCCI's published fixture: India v Sri Lanka, 1st ODI, 13 Dec 2026, 14:00 IST.
        target = datetime(2026, 12, 13, 14, 0, tzinfo=IST)
        seconds = max(0, int((target - datetime.now(IST)).total_seconds()))
        days, rem = divmod(seconds, 86400)
        hours, rem = divmod(rem, 3600)
        mins, secs = divmod(rem, 60)
        if seconds:
            timer = f"{days:02d} DAYS  :  {hours:02d} HRS  :  {mins:02d} MIN  :  {secs:02d} SEC"
            label = "INDIA 🇮🇳  vs  SRI LANKA 🇱🇰  ·  1ST ODI  ·  13 DEC 2026  ·  14:00 IST"
        else:
            timer = "FIXTURE TIME REACHED — CHECK LIVE MATCH STATUS"
            label = "INDIA ODI COUNTDOWN"
        self.odi.setText(f"<div style='font-size:11px;color:#62aab7;letter-spacing:3px'>{label}</div>"
                         f"<div style='font-size:25px;color:#3ce1f5;margin-top:10px'>{timer}</div>")

    def refresh_all(self):
        self.state.setText("● FETCHING LIVE FEEDS")
        threading.Thread(target=self._fetch_cricket, daemon=True).start()
        threading.Thread(target=self._fetch_football, daemon=True).start()
        threading.Thread(target=self._fetch_intl, daemon=True).start()
        self.refresh_weather()

    def _fetch_cricket(self):
        try:
            res = scores.get_cricket()
            body = scores.render_html("🏏 CRICKET // LIVE & TODAY (IST)", res, "cricket")
        except Exception:
            body = "<h2>CRICKET FEED</h2><p>Live score feed is temporarily unavailable. Check your internet connection.</p>"
        self.signals.loaded.emit("cricket", self._html(body))

    def _fetch_football(self):
        try:
            res = scores.get_football()
            body = scores.render_html("⚽ FOOTBALL // PL · LA LIGA · UEFA · SAUDI", res, "football")
        except Exception:
            body = "<h2>FOOTBALL FEED</h2><p>Live score feed is temporarily unavailable. Check your internet connection.</p>"
        self.signals.loaded.emit("football", self._html(body))

    def _fetch_intl(self):
        try:
            body = scores.render_intl_html(scores.get_cricket(), scores.get_football_intl())
        except Exception:
            body = "<h2>INTERNATIONAL FEED</h2><p>Live score feed is temporarily unavailable. Check your internet connection.</p>"
        self.signals.loaded.emit("intl", self._html(body))

    def refresh_weather(self):
        city = self.city.text().strip()
        if not city:
            return
        threading.Thread(target=self._fetch_weather, args=(city,), daemon=True).start()

    def _fetch_weather(self, city):
        try:
            geo = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                               params={"name": city, "count": 1, "language": "en", "format": "json"}, timeout=12).json()
            places = geo.get("results") or []
            if not places:
                raise ValueError("City not found")
            place = places[0]
            weather = requests.get("https://api.open-meteo.com/v1/forecast",
                                   params={"latitude": place["latitude"], "longitude": place["longitude"],
                                           "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m",
                                           "timezone": "auto"}, timeout=12).json().get("current", {})
            labels = {0:"Clear sky",1:"Mainly clear",2:"Partly cloudy",3:"Overcast",45:"Fog",48:"Rime fog",
                      51:"Light drizzle",53:"Drizzle",55:"Heavy drizzle",61:"Light rain",63:"Rain",65:"Heavy rain",
                      71:"Light snow",73:"Snow",75:"Heavy snow",80:"Rain showers",81:"Rain showers",82:"Heavy showers",
                      95:"Thunderstorm",96:"Thunderstorm with hail",99:"Thunderstorm with hail"}
            body = (f"<h2>ATMOSPHERIC SENSOR // {place['name'].upper()}, {place.get('country','')}</h2>"
                    f"<div class='match'><div class='score'>{weather.get('temperature_2m','—')} °C</div>"
                    f"<h3>{labels.get(weather.get('weather_code'), 'Current conditions')}</h3>"
                    f"<p>Feels like: {weather.get('apparent_temperature','—')} °C</p>"
                    f"<p>Humidity: {weather.get('relative_humidity_2m','—')}% · Wind: {weather.get('wind_speed_10m','—')} km/h</p>"
                    f"<p>Precipitation: {weather.get('precipitation','—')} mm</p></div>"
                    "<p class='muted'>Current conditions · Open-Meteo</p>")
            self.signals.loaded.emit("weather", self._html(body))
        except Exception:
            self.signals.loaded.emit("weather", self._html("<h2>WEATHER SENSOR</h2><p>Weather unavailable. Check the city name or internet connection.</p>"))

    def _show_result(self, kind, html):
        if kind == "cricket":
            self.cricket_view.browser.setHtml(html)
        elif kind == "football":
            self.football_view.browser.setHtml(html)
        elif kind == "intl":
            self.intl_view.browser.setHtml(html)
        elif kind == "weather":
            self.weather_feed_view.browser.setHtml(html)
        self.state.setText("● LIVE FEEDS ONLINE · AUTO REFRESH 30S")


class RotatingPanel(QFrame):
    """Console panel that fades through pages of text every few seconds (neon fade)."""
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QFrame{background:rgba(2,15,22,220);border:1px solid rgba(60,225,245,95);border-radius:5px;}"
                           "QLabel{border:0;background:transparent;}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 7, 8, 7)
        lay.setSpacing(4)
        self.head = QLabel(title, self)
        self.head.setStyleSheet("color:#3ce1f5;font-size:9px;font-weight:700;letter-spacing:1px;")
        self.body_label = QLabel("INITIALISING FEED…", self)
        self.body_label.setWordWrap(True)
        self.body_label.setTextFormat(Qt.TextFormat.RichText)
        self.body_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.body_label.setStyleSheet("color:#cdeff6;font-size:10px;")
        lay.addWidget(self.head)
        lay.addWidget(self.body_label, 1)
        self.fx = QGraphicsOpacityEffect(self.body_label)
        self.body_label.setGraphicsEffect(self.fx)
        self.pages, self.i = [], 0
        self.anim = QPropertyAnimation(self.fx, b"opacity", self)
        self.anim.setDuration(380)
        self.flip = QTimer(self)
        self.flip.timeout.connect(self._next)
        self.flip.start(5500)

    def set_pages(self, pages, per_page=2):
        chunks = ["<br><br>".join(pages[k:k + per_page]) for k in range(0, len(pages), per_page)]
        self.pages = chunks or ["No matches listed right now."]
        self.i %= len(self.pages)
        self.body_label.setText(self.pages[self.i])

    def _next(self):
        if len(self.pages) < 2:
            return
        self.anim.stop()
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self._swap)
        self.anim.start()

    def _swap(self):
        try:
            self.anim.finished.disconnect(self._swap)
        except TypeError:
            pass
        self.i = (self.i + 1) % len(self.pages)
        self.body_label.setText(self.pages[self.i])
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()


class ConsoleDashboard(QWidget):
    """Compact console dashboard: animated cyber banner + live cricket, football, weather, ODI countdown."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(235)
        self.signals = _Signals()
        self.signals.panel_loaded.connect(self._apply)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        self.scan = CyberBanner(compact=True, parent=self)
        root.addWidget(self.scan)
        grid = QHBoxLayout()
        grid.setSpacing(7)
        self.cricket = RotatingPanel("🏏 CRICKET 🌍")
        self.football = RotatingPanel("⚽ FOOTBALL 🌍")
        self.weather = RotatingPanel("🌦 WEATHER // PATNA")
        self.countdown = RotatingPanel("⏳ INDIA ODI COUNTDOWN")
        for panel in (self.cricket, self.football, self.weather, self.countdown):
            grid.addWidget(panel, 1)
        root.addLayout(grid, 1)
        self.count_timer = QTimer(self)
        self.count_timer.timeout.connect(self._update_countdown)
        self.count_timer.start(1000)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh)
        self.refresh_timer.start(30000)
        self._update_countdown()
        self.refresh()

    def _apply(self, panel, value):
        panel.set_pages(value if isinstance(value, list) else [value])

    def _update_countdown(self):
        target = datetime(2026, 12, 13, 14, 0, tzinfo=IST)
        seconds = max(0, int((target - datetime.now(IST)).total_seconds()))
        days, rem = divmod(seconds, 86400)
        hours, rem = divmod(rem, 3600)
        mins, secs = divmod(rem, 60)
        self.countdown.pages = [
            f"<span style='color:#3ce1f5;font-size:17px;font-weight:bold'>{days:02d}d {hours:02d}h<br>{mins:02d}m {secs:02d}s</span>"
            "<br><span style='color:#7eaab5'>IND vs SL · 1st ODI<br>13 DEC 2026 · 14:00 IST</span>"]
        self.countdown.i = 0
        self.countdown.body_label.setText(self.countdown.pages[0])

    def refresh(self):
        threading.Thread(target=self._load_cricket, daemon=True).start()
        threading.Thread(target=self._load_football, daemon=True).start()
        threading.Thread(target=self._load_weather, daemon=True).start()

    def _load_cricket(self):
        try:
            lines = scores.compact_lines(scores.get_cricket(), limit=12) or ["No cricket match listed right now."]
        except Exception:
            lines = ["Feed unavailable · check connection"]
        self.signals.panel_loaded.emit(self.cricket, lines)

    def _load_football(self):
        try:
            lines = scores.compact_lines(scores.merge(scores.get_football(), scores.get_football_intl()),
                                         limit=14) or ["Aaj koi match listed nahi."]
        except Exception:
            lines = ["Feed unavailable · check connection"]
        self.signals.panel_loaded.emit(self.football, lines)

    def _load_weather(self):
        try:
            geo = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                               params={"name": "Patna", "count": 1, "language": "en", "format": "json"}, timeout=10).json()
            place = (geo.get("results") or [])[0]
            current = requests.get("https://api.open-meteo.com/v1/forecast",
                params={"latitude": place["latitude"], "longitude": place["longitude"],
                        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
                        "timezone": "auto"}, timeout=10).json().get("current", {})
            labels = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 51: "Drizzle",
                      61: "Rain", 63: "Rain", 65: "Heavy rain", 80: "Showers", 95: "Thunderstorm"}
            html = (f"<b style='font-size:19px;color:#3ce1f5'>{current.get('temperature_2m', '—')}°C</b><br>"
                    f"{labels.get(current.get('weather_code'), 'Current conditions')}<br>"
                    f"Feels {current.get('apparent_temperature', '—')}°C<br>"
                    f"Humidity {current.get('relative_humidity_2m', '—')}%<br>"
                    f"Wind {current.get('wind_speed_10m', '—')} km/h")
        except Exception:
            html = "Weather feed unavailable · check connection"
        self.signals.panel_loaded.emit(self.weather, html)
