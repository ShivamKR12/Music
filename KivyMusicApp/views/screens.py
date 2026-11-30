import time

from kivymd.uix.screen import MDScreen
from kivymd.app import MDApp
from kivy.metrics import dp
from kivy.properties import StringProperty, NumericProperty, BooleanProperty
from kivy.clock import Clock


def dispatch_recycled_row_tap(screen, touch, start, recycle_view_ids):
    """Screen-level tap fallback for rows inside nested ScrollViews.

    The parent ScrollView can consume a tap before a `RecycleView` row receives
    its own `on_touch_up`, leaving `ButtonBehavior.on_release` undispatched.
    Screens receive the touch in window coordinates, so a collision test here
    is reliable. Only fires if the row did not already handle the release.
    """
    if start is None:
        return False
    if abs(touch.x - start[0]) > dp(10) or abs(touch.y - start[1]) > dp(10):
        return False
    candidates = list(screen.walk())
    for view in candidates:
        if not hasattr(view, "on_release") or getattr(view, "disabled", False):
            continue
        if not view.collide_point(*start):
            continue
        if getattr(view, "_last_release_time", 0.0) >= touch.time_start:
            return False  # normal on_release already fired; avoid duplicate
        view.dispatch("on_release")
        return True
    return False


class SplashScreen(MDScreen):
    pass

class HomeScreen(MDScreen):
    pass

class SearchScreen(MDScreen):
    pass

class LibraryScreen(MDScreen):
    pass

class SettingsScreen(MDScreen):
    pass

class PlayerScreen(MDScreen):
    is_description_expanded = BooleanProperty(False)

    def toggle_description(self):
        self.is_description_expanded = not self.is_description_expanded

    def on_enter(self, *args):
        super().on_enter(*args)
        if "player_animated_bg" in self.ids:
            self.ids.player_animated_bg.start_animation()
        app = MDApp.get_running_app()
        if app and hasattr(app, "populate_inline_lyrics"):
            app.populate_inline_lyrics()

    def on_leave(self, *args):
        super().on_leave(*args)
        if "player_animated_bg" in self.ids:
            self.ids.player_animated_bg.stop_animation()


class LyricsScreen(MDScreen):
    has_synced_lyrics = BooleanProperty(False)
    show_offset_controls = BooleanProperty(False)

    def toggle_offset_controls(self):
        self.show_offset_controls = not self.show_offset_controls

    def on_enter(self, *args):
        super().on_enter(*args)
        if "lyrics_animated_bg" in self.ids:
            self.ids.lyrics_animated_bg.start_animation()
        app = MDApp.get_running_app()
        if app:
            if hasattr(app, "update_player_animated_bg"):
                app.update_player_animated_bg()
            if hasattr(app, "populate_fullscreen_lyrics"):
                app.populate_fullscreen_lyrics()

    def on_leave(self, *args):
        super().on_leave(*args)
        self.show_offset_controls = False
        if "lyrics_animated_bg" in self.ids:
            self.ids.lyrics_animated_bg.stop_animation()
        app = MDApp.get_running_app()
        if app and hasattr(app, "lyrics_coord") and app.lyrics_coord:
            app.lyrics_coord._cleanup_sheet_timers()

class AnalyticsScreen(MDScreen):
    total_tracks_text = StringProperty("0 Tracks")
    total_artists_text = StringProperty("0 Artists")
    total_playtime_text = StringProperty("0h 0m")
    most_played_text = StringProperty("None")

    bar_mon_h = NumericProperty(0.2)
    bar_tue_h = NumericProperty(0.2)
    bar_wed_h = NumericProperty(0.2)
    bar_thu_h = NumericProperty(0.2)
    bar_fri_h = NumericProperty(0.2)
    bar_sat_h = NumericProperty(0.2)
    bar_sun_h = NumericProperty(0.2)

    segment_1_name = StringProperty("Top Artist 1")
    segment_1_pct = StringProperty("40%")
    segment_1_end = NumericProperty(144)

    segment_2_name = StringProperty("Top Artist 2")
    segment_2_pct = StringProperty("35%")
    segment_2_end = NumericProperty(270)

    segment_3_name = StringProperty("Top Artist 3")
    segment_3_pct = StringProperty("25%")
    segment_3_end = NumericProperty(360)

    # Data loading is handled by MusicApp.switch_screen(); a former on_enter
    # duplicate ran 6 SQL queries a second time on every visit.

class NotificationScreen(MDScreen):
    pass

NotificationsScreen = NotificationScreen
    
class RecentlyPlayedScreen(MDScreen):
    # Data loading is handled by MusicApp.switch_screen() (see note above).
    pass

class WrappedScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.carousel_event = None

    def on_enter(self, *args):
        # Reset carousel to first slide
        self.ids.wrapped_carousel.index = 0
        # Start auto-advance every 3 seconds
        self.carousel_event = Clock.schedule_interval(self.advance_slide, 3)

    def on_leave(self, *args):
        # Stop auto-advance
        if self.carousel_event:
            self.carousel_event.cancel()
            self.carousel_event = None

    def advance_slide(self, dt):
        carousel = self.ids.wrapped_carousel
        # Advance slide using native Carousel load_next
        max_slides = 3 # Hardcoding to 3 since we have exactly 3 slides
        if carousel.index < max_slides - 1:
            carousel.load_next()
        else:
            # End of wrapped, return to library
            from kivymd.app import MDApp
            app = MDApp.get_running_app()
            if app:
                app.go_back()
            elif self.manager:
                self.manager.current = "library"

class AlbumScreen(MDScreen): pass
class ArtistScreen(MDScreen): pass
class PlaylistScreen(MDScreen): pass
class BrowseScreen(MDScreen): pass
class PodcastsScreen(MDScreen): pass
class MoodScreen(MDScreen): pass
class EqualizerScreen(MDScreen): pass
class ListenTogetherScreen(MDScreen): pass
class AuthScreen(MDScreen): pass
class FavoritesScreen(MDScreen): pass


def _screen_touch_down(self, touch):
    if self.collide_point(*touch.pos):
        self._row_tap_start = (touch.x, touch.y)
    return MDScreen.on_touch_down(self, touch)


def _screen_touch_up(self, touch):
    start = getattr(self, "_row_tap_start", None)
    self._row_tap_start = None
    result = MDScreen.on_touch_up(self, touch)
    if dispatch_recycled_row_tap(self, touch, start):
        return True
    return result


for _tap_screen in (
    LibraryScreen, SearchScreen, PlaylistScreen, FavoritesScreen,
    RecentlyPlayedScreen, AlbumScreen, ArtistScreen, BrowseScreen,
    PodcastsScreen, MoodScreen, HomeScreen,
):
    _tap_screen.on_touch_down = _screen_touch_down
    _tap_screen.on_touch_up = _screen_touch_up