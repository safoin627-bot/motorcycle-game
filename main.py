import array
import io
import json
import math
import os
import random
import sys
import wave
from dataclasses import dataclass

import pygame

# ---------------------------------------------------------------------------
# PLATFORM & CONFIG
# ---------------------------------------------------------------------------
IS_ANDROID = "ANDROID_ARGUMENT" in os.environ
WIDTH, HEIGHT = (1280, 720)
FPS = 60
SAVE_FILE = "save_data.json"

# ---------------------------------------------------------------------------
# 10 UNLOCKABLE MOTORCYCLES
# ---------------------------------------------------------------------------
BIKES = [
    {"id": 0, "name": "Street 125", "max_kmh": 150, "accel": 42, "brake": 85, "wheelie_gain": 1.0, "fuel_max": 100, "price": 0, "color": (56, 189, 248)},
    {"id": 1, "name": "Dirt X250", "max_kmh": 175, "accel": 50, "brake": 92, "wheelie_gain": 1.25, "fuel_max": 110, "price": 600, "color": (74, 222, 128)},
    {"id": 2, "name": "Naked 400", "max_kmh": 200, "accel": 58, "brake": 100, "wheelie_gain": 1.15, "fuel_max": 120, "price": 1400, "color": (251, 191, 36)},
    {"id": 3, "name": "Stunt 600", "max_kmh": 225, "accel": 66, "brake": 110, "wheelie_gain": 1.45, "fuel_max": 125, "price": 2600, "color": (244, 114, 182)},
    {"id": 4, "name": "Cruiser 750", "max_kmh": 240, "accel": 62, "brake": 105, "wheelie_gain": 1.05, "fuel_max": 160, "price": 3800, "color": (167, 139, 250)},
    {"id": 5, "name": "Sport R6", "max_kmh": 268, "accel": 76, "brake": 122, "wheelie_gain": 1.2, "fuel_max": 135, "price": 5500, "color": (248, 113, 113)},
    {"id": 6, "name": "Turbo 900", "max_kmh": 290, "accel": 84, "brake": 128, "wheelie_gain": 1.3, "fuel_max": 145, "price": 7800, "color": (251, 146, 60)},
    {"id": 7, "name": "Superbike 1K", "max_kmh": 318, "accel": 94, "brake": 138, "wheelie_gain": 1.35, "fuel_max": 150, "price": 11000, "color": (45, 212, 191)},
    {"id": 8, "name": "Hyper V4", "max_kmh": 345, "accel": 106, "brake": 148, "wheelie_gain": 1.5, "fuel_max": 165, "price": 16000, "color": (96, 165, 250)},
    {"id": 9, "name": "Apex GT-X", "max_kmh": 380, "accel": 120, "brake": 160, "wheelie_gain": 1.65, "fuel_max": 185, "price": 24000, "color": (250, 204, 21)},
]

# ---------------------------------------------------------------------------
# SYNTHESIZED SOUND EFFECTS (ZERO EXTERNAL FILES)
# ---------------------------------------------------------------------------
def make_tone(freq=440, duration=0.12, volume=0.25, wave_type="sine", slide=0):
    try:
        sr = 22050
        n = int(sr * duration)
        samples = array.array("h")
        phase = 0.0
        for i in range(n):
            t = i / n
            f = max(40, freq + slide * t)
            phase += 2.0 * math.pi * f / sr
            if wave_type == "square":
                s = 1.0 if math.sin(phase) >= 0 else -1.0
            elif wave_type == "saw":
                s = 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
            else:
                s = math.sin(phase)
            env = 1.0 - t
            samples.append(int(max(-32767, min(32767, s * env * volume * 32767))))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(samples.tobytes())
        buf.seek(0)
        return pygame.mixer.Sound(file=buf)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# SAVE / LOAD
# ---------------------------------------------------------------------------
def default_save():
    return {
        "money": 300,
        "owned": [0],
        "selected": 0,
        "best_dist": 0,
        "best_wheelie": 0.0,
        "sound": True,
        "weather": True,
        "touch_ui": IS_ANDROID,
    }


def load_save():
    if os.path.exists(SAVE_FILE):
        try:
            with open(SAVE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            base = default_save()
            base.update(data)
            return base
        except Exception:
            pass
    return default_save()


def persist_save(data):
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# ENTITIES
# ---------------------------------------------------------------------------
@dataclass
class TrafficCar:
    lane: int
    y: float
    speed: float
    color: tuple
    length: float = 92
    width: float = 52


@dataclass
class PoliceUnit:
    lane: float
    y: float
    kind: str  # "bike" or "car"
    siren_phase: float = 0.0


@dataclass
class GasStation:
    y: float
    side: int  # 1 = right shoulder
    refueled: bool = False


@dataclass
class Popup:
    text: str
    x: float
    y: float
    color: tuple
    timer: float = 1.2


# ---------------------------------------------------------------------------
# MAIN GAME CLASS
# ---------------------------------------------------------------------------
class MotoWheelieGame:
    def __init__(self):
        pygame.init()
        try:
            pygame.mixer.init(22050, -16, 1, 512)
        except Exception:
            pass

        flags = pygame.FULLSCREEN if IS_ANDROID else 0
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
        pygame.display.set_caption("MOTO WHEELIE: POLICE ESCAPE")
        self.clock = pygame.time.Clock()

        self.font_xs = pygame.font.SysFont("arial", 16, bold=True)
        self.font_sm = pygame.font.SysFont("arial", 22, bold=True)
        self.font_md = pygame.font.SysFont("arial", 30, bold=True)
        self.font_lg = pygame.font.SysFont("arial", 50, bold=True)

        self.save = load_save()
        self.state = "MENU"  # MENU, PLAY, PAUSE, SHOP, GARAGE, SETTINGS, GAMEOVER

        # Sounds
        self.sfx_cash = make_tone(880, 0.14, 0.25, "sine", slide=440)
        self.sfx_crash = make_tone(120, 0.35, 0.35, "saw", slide=-80)
        self.sfx_siren = make_tone(640, 0.22, 0.16, "square", slide=280)
        self.sfx_fuel = make_tone(520, 0.18, 0.2, "sine", slide=220)
        self.siren_cd = 0.0

        # Touch buttons state
        self.touch_state = {"left": False, "right": False, "accel": False, "brake": False, "wheelie": False}
        self.touch_rects = {
            "left": pygame.Rect(28, HEIGHT - 120, 96, 86),
            "right": pygame.Rect(140, HEIGHT - 120, 96, 86),
            "wheelie": pygame.Rect(WIDTH - 340, HEIGHT - 125, 110, 92),
            "brake": pygame.Rect(WIDTH - 218, HEIGHT - 120, 96, 86),
            "accel": pygame.Rect(WIDTH - 110, HEIGHT - 120, 90, 86),
        }

        self.reset_run()

    def bike(self):
        return BIKES[self.save["selected"]]

    def reset_run(self):
        b = self.bike()
        self.speed_kmh = 0.0
        self.lane_x = 0.0  # -1.5 to 1.5 lanes
        self.distance_m = 0.0
        self.fuel = float(b["fuel_max"])
        self.wheelie_active = False
        self.wheelie_angle = 0.0
        self.wheelie_time = 0.0
        self.wheelie_combo = 1.0
        self.run_earnings = 0
        self.wanted = 1
        self.escape_timer = 0.0
        self.crash_timer = 0.0
        self.time_of_day = 0.0
        self.rain_drops = [(random.randint(0, WIDTH), random.randint(0, HEIGHT)) for _ in range(70)]
        self.traffic = []
        self.police = [PoliceUnit(lane=0.0, y=HEIGHT + 80, kind="bike")]
        self.gas_stations = [GasStation(y=-1400, side=1)]
        self.popups = []
        self.notice = "GO! Hold SPACE to wheelie and earn cash!"
        self.notice_timer = 3.0
        self.spawn_cd = 1.0
        self.road_scroll = 0.0
        self.refueling = False
        self.fuel_cost_per_unit = 0.65

    def play_sfx(self, sfx):
        if self.save["sound"] and sfx:
            sfx.play()

    def award_wheelie(self):
        t = self.wheelie_time
        if t < 0.45:
            return
        if t < 1.2:
            base, label = 50, "SHORT WHEELIE"
        elif t < 2.5:
            base, label = 150, "MEDIUM WHEELIE"
        elif t < 4.5:
            base, label = 350, "LONG WHEELIE"
        else:
            base, label = 700, "EXTREME WHEELIE"

        speed_bonus = 1.0 + (self.speed_kmh / 260.0)
        reward = int(min(2500, base * speed_bonus * self.wheelie_combo))
        self.save["money"] += reward
        self.run_earnings += reward
        self.save["best_wheelie"] = max(self.save["best_wheelie"], round(t, 2))
        self.wheelie_combo = min(3.0, self.wheelie_combo + 0.2)
        self.popups.append(Popup(f"{label} +${reward}", WIDTH // 2, HEIGHT - 230, (74, 222, 128)))
        self.play_sfx(self.sfx_cash)
        persist_save(self.save)

    # -----------------------------------------------------------------------
    # UPDATE
    # -----------------------------------------------------------------------
    def update(self, dt):
        if self.state != "PLAY":
            return

        b = self.bike()
        keys = pygame.key.get_pressed()
        accel = keys[pygame.K_w] or keys[pygame.K_UP] or self.touch_state["accel"]
        brake = keys[pygame.K_s] or keys[pygame.K_DOWN] or self.touch_state["brake"]
        left = keys[pygame.K_a] or keys[pygame.K_LEFT] or self.touch_state["left"]
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT] or self.touch_state["right"]
        wheelie = keys[pygame.K_SPACE] or self.touch_state["wheelie"]

        # Crash recovery
        if self.crash_timer > 0:
            self.crash_timer -= dt
            self.speed_kmh *= 0.92
            self.wheelie_angle *= 0.85
            return

        # Fuel empty stop
        if self.fuel <= 0:
            self.speed_kmh = max(0.0, self.speed_kmh - 55 * dt)
            self.notice = "OUT OF FUEL! Pull into a Gas Station!"
            self.notice_timer = 1.0
        else:
            if accel:
                self.speed_kmh += b["accel"] * dt
            elif brake:
                self.speed_kmh -= b["brake"] * dt
            else:
                self.speed_kmh -= 18 * dt
            self.speed_kmh = max(0.0, min(float(b["max_kmh"]), self.speed_kmh))

        # Steering
        steer = (1.0 if right else 0.0) - (1.0 if left else 0.0)
        steer_speed = 2.8 * (0.45 + 0.55 * min(1.0, self.speed_kmh / 120.0))
        self.lane_x += steer * steer_speed * dt
        self.lane_x = max(-1.6, min(1.9, self.lane_x))

        # Wheelie physics
        if wheelie and self.speed_kmh > 35 and self.fuel > 0:
            self.wheelie_active = True
            self.wheelie_angle = min(38.0, self.wheelie_angle + 68.0 * b["wheelie_gain"] * dt)
            self.wheelie_time += dt
        else:
            if self.wheelie_active:
                self.award_wheelie()
            self.wheelie_active = False
            self.wheelie_time = 0.0
            self.wheelie_angle = max(0.0, self.wheelie_angle - 78.0 * dt)

        # Scroll & distance
        px_per_sec = self.speed_kmh * 4.2
        self.road_scroll = (self.road_scroll + px_per_sec * dt) % 120
        self.distance_m += (self.speed_kmh / 3.6) * dt
        self.time_of_day = (self.time_of_day + dt * 0.015) % 1.0

        # Fuel consumption
        burn = (0.8 + (self.speed_kmh / 110.0) ** 1.45) * dt
        self.fuel = max(0.0, self.fuel - burn)
        if self.fuel < b["fuel_max"] * 0.2 and self.notice_timer <= 0:
            self.notice = "LOW FUEL! Watch for green GAS station ahead!"
            self.notice_timer = 2.0

        # Wanted level scaling (1 to 5)
        target_wanted = min(5, 1 + int(self.distance_m // 700))
        if target_wanted > self.wanted:
            self.wanted = target_wanted
            self.notice = f"WANTED LEVEL {self.wanted}! POLICE SPEEDING UP!"
            self.notice_timer = 2.6
            if len(self.police) < min(4, self.wanted):
                kind = "car" if self.wanted >= 2 else "bike"
                self.police.append(PoliceUnit(lane=random.uniform(-1.0, 1.0), y=HEIGHT + 120, kind=kind))

        # Spawn traffic
        self.spawn_cd -= dt
        if self.spawn_cd <= 0 and self.speed_kmh > 20:
            self.spawn_cd = max(0.45, 1.35 - self.wanted * 0.14)
            lane = random.choice([-1, 0, 1])
            color = random.choice([(226, 232, 240), (248, 113, 113), (251, 191, 36), (148, 163, 184), (56, 189, 248)])
            self.traffic.append(TrafficCar(lane=lane, y=-120, speed=random.uniform(70, 145), color=color))

        # Update traffic & collisions
        player_screen_x = self.lane_to_x(self.lane_x)
        player_rect = pygame.Rect(player_screen_x - 18, HEIGHT - 205, 36, 70)

        for car in self.traffic[:]:
            rel_speed = (self.speed_kmh - car.speed) * 3.8
            car.y += rel_speed * dt
            if car.y > HEIGHT + 180 or car.y < -400:
                self.traffic.remove(car)
                continue
            cx = self.lane_to_x(car.lane)
            crect = pygame.Rect(cx - car.width / 2, car.y, car.width, car.length)
            if player_rect.colliderect(crect):
                self.trigger_crash()
                self.traffic.remove(car)

        # Gas stations
        self.refueling = False
        for gs in self.gas_stations[:]:
            gs.y += px_per_sec * dt
            if not gs.refueled and HEIGHT - 260 <= gs.y <= HEIGHT - 80 and self.lane_x > 1.15:
                needed = b["fuel_max"] - self.fuel
                cost = int(needed * self.fuel_cost_per_unit)
                if needed > 1 and self.save["money"] >= cost:
                    self.save["money"] -= cost
                    self.fuel = float(b["fuel_max"])
                    gs.refueled = True
                    self.refueling = True
                    self.popups.append(Popup(f"REFUELED! -${cost}", player_screen_x, HEIGHT - 240, (56, 189, 248)))
                    self.play_sfx(self.sfx_fuel)
                    persist_save(self.save)
                elif needed > 1:
                    # Emergency free splash if broke
                    self.fuel = min(float(b["fuel_max"]), self.fuel + 35)
                    gs.refueled = True
                    self.popups.append(Popup("EMERGENCY +35 FUEL", player_screen_x, HEIGHT - 240, (250, 204, 21)))
            if gs.y > HEIGHT + 300:
                self.gas_stations.remove(gs)
        if len(self.gas_stations) == 0:
            self.gas_stations.append(GasStation(y=-random.randint(1500, 2300), side=1))

        # Police AI
        self.siren_cd -= dt
        closest_police = 9999
        for p in self.police:
            p.siren_phase += dt * 10.0
            chase_speed = 115 + self.wanted * 34 + (15 if p.kind == "bike" else 0)
            rel = (self.speed_kmh - chase_speed) * 2.2
            p.y += rel * dt
            p.y = max(HEIGHT - 190, min(HEIGHT + 380, p.y))
            p.lane += (self.lane_x - p.lane) * min(1.0, dt * (2.2 + self.wanted * 0.35))
            closest_police = min(closest_police, abs(p.y - (HEIGHT - 180)))
            px = self.lane_to_x(p.lane)
            prect = pygame.Rect(px - 22, p.y, 44, 66)
            if player_rect.colliderect(prect) and self.speed_kmh < 110:
                self.save["best_dist"] = max(self.save["best_dist"], int(self.distance_m))
                persist_save(self.save)
                self.state = "GAMEOVER"
                self.play_sfx(self.sfx_crash)
                return

        if closest_police < 340 and self.siren_cd <= 0:
            self.play_sfx(self.sfx_siren)
            self.siren_cd = 1.6

        if closest_police > 360 and self.speed_kmh > 140:
            self.escape_timer += dt
            if self.escape_timer > 4.0:
                bonus = 150 * self.wanted
                self.save["money"] += bonus
                self.run_earnings += bonus
                self.wanted = max(1, self.wanted - 1)
                self.escape_timer = 0.0
                self.popups.append(Popup(f"ESCAPED PURSUIT! +${bonus}", WIDTH // 2, 160, (56, 189, 248)))
                self.play_sfx(self.sfx_cash)
                persist_save(self.save)
        else:
            self.escape_timer = max(0.0, self.escape_timer - dt * 0.5)

        # Rain
        if self.save["weather"]:
            new_rain = []
            for rx, ry in self.rain_drops:
                ry += 560 * dt
                rx -= 90 * dt
                if ry > HEIGHT:
                    ry = -10
                    rx = random.randint(0, WIDTH + 120)
                new_rain.append((rx, ry))
            self.rain_drops = new_rain

        # Popups & notice
        for pop in self.popups[:]:
            pop.y -= 42 * dt
            pop.timer -= dt
            if pop.timer <= 0:
                self.popups.remove(pop)
        if self.notice_timer > 0:
            self.notice_timer -= dt

        if self.distance_m > self.save["best_dist"]:
            self.save["best_dist"] = int(self.distance_m)

    def trigger_crash(self):
        self.crash_timer = 1.1
        self.speed_kmh *= 0.28
        self.wheelie_active = False
        self.wheelie_time = 0.0
        self.wheelie_angle = 0.0
        self.wheelie_combo = 1.0
        self.popups.append(Popup("CRASH! RECOVERING...", WIDTH // 2, HEIGHT - 260, (248, 113, 113)))
        self.play_sfx(self.sfx_crash)

    def lane_to_x(self, lane):
        return WIDTH // 2 + lane * 135

    # -----------------------------------------------------------------------
    # DRAWING
    # -----------------------------------------------------------------------
    def draw_world(self):
        # Day/night sky
        night = 0.5 - 0.5 * math.cos(self.time_of_day * math.tau)
        sky = (
            int(18 + (56 - 18) * (1 - night)),
            int(28 + (95 - 28) * (1 - night)),
            int(52 + (148 - 52) * (1 - night)),
        )
        self.screen.fill(sky)

        # Desert shoulders
        pygame.draw.rect(self.screen, (116, 92, 62), (0, 0, WIDTH // 2 - 270, HEIGHT))
        pygame.draw.rect(self.screen, (116, 92, 62), (WIDTH // 2 + 270, 0, WIDTH, HEIGHT))

        # Highway asphalt
        road_rect = pygame.Rect(WIDTH // 2 - 270, 0, 540, HEIGHT)
        pygame.draw.rect(self.screen, (30, 41, 59), road_rect)
        pygame.draw.line(self.screen, (250, 204, 21), (road_rect.left + 8, 0), (road_rect.left + 8, HEIGHT), 6)
        pygame.draw.line(self.screen, (250, 204, 21), (road_rect.right - 8, 0), (road_rect.right - 8, HEIGHT), 6)

        # Dashed lane markers
        for lx in (WIDTH // 2 - 90, WIDTH // 2 + 90):
            y = -120 + self.road_scroll
            while y < HEIGHT:
                pygame.draw.rect(self.screen, (226, 232, 240), (lx - 4, y, 8, 56), border_radius=4)
                y += 120

        # Gas stations
        for gs in self.gas_stations:
            gx = WIDTH // 2 + 260
            pygame.draw.rect(self.screen, (22, 163, 74), (gx, gs.y - 70, 175, 130), border_radius=12)
            pygame.draw.rect(self.screen, (240, 253, 244), (gx + 10, gs.y - 58, 155, 36), border_radius=6)
            lbl = self.font_sm.render("GAS $0.65/L", True, (22, 101, 52))
            self.screen.blit(lbl, (gx + 22, gs.y - 52))

        # Traffic cars
        for car in self.traffic:
            cx = self.lane_to_x(car.lane)
            pygame.draw.rect(self.screen, car.color, (cx - car.width / 2, car.y, car.width, car.length), border_radius=10)
            pygame.draw.rect(self.screen, (15, 23, 42), (cx - car.width / 2 + 6, car.y + 18, car.width - 12, 22), border_radius=4)

        # Police units
        for p in self.police:
            px = self.lane_to_x(p.lane)
            w, h = (48, 84) if p.kind == "car" else (30, 58)
            pygame.draw.rect(self.screen, (15, 23, 42), (px - w / 2, p.y, w, h), border_radius=8)
            flash = int(p.siren_phase) % 2 == 0
            c1 = (239, 68, 68) if flash else (59, 130, 246)
            c2 = (59, 130, 246) if flash else (239, 68, 68)
            pygame.draw.rect(self.screen, c1, (px - w / 2 + 4, p.y + 16, w / 2 - 4, 10))
            pygame.draw.rect(self.screen, c2, (px, p.y + 16, w / 2 - 4, 10))

        # Player motorcycle with visible front-wheel lift during wheelie
        self.draw_player_bike(self.lane_to_x(self.lane_x), HEIGHT - 170)

        # Rain overlay
        if self.save["weather"]:
            for rx, ry in self.rain_drops:
                pygame.draw.line(self.screen, (186, 230, 253), (rx, ry), (rx - 4, ry + 16), 1)

    def draw_player_bike(self, x, y):
        b = self.bike()
        lift = self.wheelie_angle * 0.9
        # Shadow
        pygame.draw.ellipse(self.screen, (10, 15, 28), (x - 24, y + 32, 48, 16))
        # Rear wheel (grounded)
        pygame.draw.ellipse(self.screen, (15, 23, 42), (x - 9, y + 10, 18, 34))
        # Body frame tilting up
        pygame.draw.line(self.screen, b["color"], (x, y + 22), (x, y - 16 - lift * 0.6), 14)
        # Front wheel (lifts visibly)
        pygame.draw.ellipse(self.screen, (15, 23, 42), (x - 8, y - 40 - lift, 16, 30))
        # Rider helmet
        pygame.draw.circle(self.screen, (248, 250, 252), (int(x), int(y - 12 - lift * 0.45)), 11)
        pygame.draw.rect(self.screen, (56, 189, 248), (x - 7, y - 16 - lift * 0.45, 14, 6), border_radius=3)

        if self.wheelie_active:
            txt = self.font_sm.render(f"WHEELIE {self.wheelie_time:.1f}s  x{self.wheelie_combo:.1f}", True, (250, 204, 21))
            self.screen.blit(txt, (x - txt.get_width() // 2, y - 82 - lift * 0.5))

    def draw_hud(self):
        b = self.bike()
        # Top bar
        pygame.draw.rect(self.screen, (15, 23, 42), (16, 14, WIDTH - 32, 62), border_radius=14)
        money_t = self.font_md.render(f"${self.save['money']:,}", True, (74, 222, 128))
        speed_t = self.font_md.render(f"{int(self.speed_kmh)} KM/H", True, (248, 250, 252))
        dist_t = self.font_sm.render(f"{int(self.distance_m)} m", True, (148, 163, 184))
        wanted_t = self.font_sm.render("WANTED " + "★" * self.wanted + "☆" * (5 - self.wanted), True, (248, 113, 113))

        self.screen.blit(money_t, (34, 26))
        self.screen.blit(speed_t, (260, 26))
        self.screen.blit(dist_t, (465, 32))
        self.screen.blit(wanted_t, (WIDTH - 260, 32))

        # Fuel bar
        fuel_pct = self.fuel / float(b["fuel_max"])
        bar_col = (74, 222, 128) if fuel_pct > 0.35 else (248, 113, 113)
        pygame.draw.rect(self.screen, (51, 65, 85), (620, 34, 220, 20), border_radius=10)
        pygame.draw.rect(self.screen, bar_col, (620, 34, int(220 * fuel_pct), 20), border_radius=10)
        self.screen.blit(self.font_xs.render("FUEL", True, (248, 250, 252)), (570, 34))

        if self.notice_timer > 0:
            nt = self.font_sm.render(self.notice, True, (250, 204, 21))
            self.screen.blit(nt, (WIDTH // 2 - nt.get_width() // 2, 92))

        for pop in self.popups:
            pt = self.font_md.render(pop.text, True, pop.color)
            self.screen.blit(pt, (pop.x - pt.get_width() // 2, pop.y))

        # Touch buttons (Android or enabled in settings)
        if self.save["touch_ui"]:
            labels = {"left": "◀", "right": "▶", "wheelie": "WHEELIE", "brake": "BRAKE", "accel": "GAS"}
            for key, rect in self.touch_rects.items():
                col = (56, 189, 248) if self.touch_state[key] else (30, 41, 59)
                pygame.draw.rect(self.screen, col, rect, border_radius=16)
                pygame.draw.rect(self.screen, (148, 163, 184), rect, 2, border_radius=16)
                lt = self.font_xs.render(labels[key], True, (255, 255, 255))
                self.screen.blit(lt, (rect.centerx - lt.get_width() // 2, rect.centery - lt.get_height() // 2))

    # -----------------------------------------------------------------------
    # MENUS
    # -----------------------------------------------------------------------
    def draw_button(self, rect, text, color=(37, 99, 235)):
        pygame.draw.rect(self.screen, color, rect, border_radius=12)
        t = self.font_sm.render(text, True, (255, 255, 255))
        self.screen.blit(t, (rect.centerx - t.get_width() // 2, rect.centery - t.get_height() // 2))
        return rect

    def draw_menu(self):
        self.draw_world()
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 15, 28, 185))
        self.screen.blit(overlay, (0, 0))

        title = self.font_lg.render("MOTO WHEELIE: POLICE ESCAPE", True, (250, 204, 21))
        self.screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 110))
        sub = self.font_sm.render(
            f"Money: ${self.save['money']:,}   |   Bike: {self.bike()['name']}   |   Best: {self.save['best_dist']} m",
            True, (226, 232, 240)
        )
        self.screen.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 180))

        self.menu_btns = {
            "PLAY": self.draw_button(pygame.Rect(WIDTH // 2 - 140, 260, 280, 56), "PLAY", (22, 163, 74)),
            "SHOP": self.draw_button(pygame.Rect(WIDTH // 2 - 140, 330, 280, 52), "MOTORCYCLE SHOP", (37, 99, 235)),
            "GARAGE": self.draw_button(pygame.Rect(WIDTH // 2 - 140, 396, 280, 52), "GARAGE", (79, 70, 229)),
            "SETTINGS": self.draw_button(pygame.Rect(WIDTH // 2 - 140, 462, 280, 52), "SETTINGS", (51, 65, 85)),
        }

    def draw_shop(self, only_owned=False):
        self.screen.fill((15, 23, 42))
        heading = "GARAGE (OWNED BIKES)" if only_owned else "MOTORCYCLE SHOP (10 BIKES)"
        self.screen.blit(self.font_md.render(heading, True, (250, 204, 21)), (36, 24))
        self.screen.blit(self.font_md.render(f"${self.save['money']:,}", True, (74, 222, 128)), (WIDTH - 220, 24))

        self.shop_btns = []
        bikes = [b for b in BIKES if (not only_owned or b["id"] in self.save["owned"])]
        for idx, b in enumerate(bikes):
            col_i = idx % 2
            row_i = idx // 2
            x = 40 + col_i * 610
            y = 84 + row_i * 106
            rect = pygame.Rect(x, y, 580, 92)
            pygame.draw.rect(self.screen, (30, 41, 59), rect, border_radius=12)
            pygame.draw.rect(self.screen, b["color"], (x + 12, y + 16, 18, 60), border_radius=6)

            self.screen.blit(self.font_sm.render(f"{b['name']}  ({b['max_kmh']} KM/H)", True, (248, 250, 252)), (x + 42, y + 14))
            stats = f"Accel {b['accel']}  |  Wheelie x{b['wheelie_gain']}  |  Fuel {b['fuel_max']}L"
            self.screen.blit(self.font_xs.render(stats, True, (148, 163, 184)), (x + 42, y + 48))

            btn_rect = pygame.Rect(x + 420, y + 24, 140, 44)
            owned = b["id"] in self.save["owned"]
            selected = b["id"] == self.save["selected"]
            if selected:
                self.draw_button(btn_rect, "SELECTED", (22, 163, 74))
            elif owned:
                self.draw_button(btn_rect, "RIDE", (37, 99, 235))
            else:
                can = self.save["money"] >= b["price"]
                self.draw_button(btn_rect, f"${b['price']:,}", (217, 119, 6) if can else (71, 85, 105))
            self.shop_btns.append((btn_rect, b))

        self.back_btn = self.draw_button(pygame.Rect(WIDTH // 2 - 110, HEIGHT - 70, 220, 48), "BACK", (51, 65, 85))

    def draw_settings(self):
        self.screen.fill((15, 23, 42))
        self.screen.blit(self.font_md.render("SETTINGS", True, (250, 204, 21)), (WIDTH // 2 - 80, 70))
        self.set_btns = {
            "sound": self.draw_button(pygame.Rect(WIDTH // 2 - 170, 180, 340, 56), f"SOUND: {'ON' if self.save['sound'] else 'OFF'}"),
            "weather": self.draw_button(pygame.Rect(WIDTH // 2 - 170, 256, 340, 56), f"RAIN WEATHER: {'ON' if self.save['weather'] else 'OFF'}"),
            "touch_ui": self.draw_button(pygame.Rect(WIDTH // 2 - 170, 332, 340, 56), f"TOUCH CONTROLS: {'ON' if self.save['touch_ui'] else 'OFF'}"),
            "back": self.draw_button(pygame.Rect(WIDTH // 2 - 120, 440, 240, 52), "BACK", (51, 65, 85)),
        }

    def draw_pause(self):
        self.draw_world()
        self.draw_hud()
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((10, 15, 28, 175))
        self.screen.blit(ov, (0, 0))
        self.screen.blit(self.font_lg.render("PAUSED", True, (255, 255, 255)), (WIDTH // 2 - 96, 180))
        self.pause_btns = {
            "resume": self.draw_button(pygame.Rect(WIDTH // 2 - 130, 280, 260, 54), "RESUME", (22, 163, 74)),
            "menu": self.draw_button(pygame.Rect(WIDTH // 2 - 130, 354, 260, 54), "MAIN MENU", (51, 65, 85)),
        }

    def draw_gameover(self):
        self.draw_world()
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((60, 10, 15, 190))
        self.screen.blit(ov, (0, 0))
        t = self.font_lg.render("BUSTED BY POLICE!", True, (248, 113, 113))
        self.screen.blit(t, (WIDTH // 2 - t.get_width() // 2, 170))
        s = self.font_md.render(f"Earned This Run: ${self.run_earnings:,}  |  Distance: {int(self.distance_m)} m", True, (248, 250, 252))
        self.screen.blit(s, (WIDTH // 2 - s.get_width() // 2, 250))
        self.over_btns = {
            "retry": self.draw_button(pygame.Rect(WIDTH // 2 - 130, 340, 260, 54), "PLAY AGAIN", (22, 163, 74)),
            "menu": self.draw_button(pygame.Rect(WIDTH // 2 - 130, 412, 260, 54), "MAIN MENU", (51, 65, 85)),
        }

    # -----------------------------------------------------------------------
    # EVENTS & LOOP
    # -----------------------------------------------------------------------
    def handle_click(self, pos):
        if self.state == "MENU":
            for k, rect in self.menu_btns.items():
                if rect.collidepoint(pos):
                    if k == "PLAY":
                        self.reset_run()
                        self.state = "PLAY"
                    else:
                        self.state = k
        elif self.state in ("SHOP", "GARAGE"):
            if self.back_btn.collidepoint(pos):
                self.state = "MENU"
                return
            for rect, b in self.shop_btns:
                if rect.collidepoint(pos):
                    if b["id"] in self.save["owned"]:
                        self.save["selected"] = b["id"]
                        persist_save(self.save)
                    elif self.save["money"] >= b["price"]:
                        self.save["money"] -= b["price"]
                        self.save["owned"].append(b["id"])
                        self.save["selected"] = b["id"]
                        self.play_sfx(self.sfx_cash)
                        persist_save(self.save)
        elif self.state == "SETTINGS":
            if self.set_btns["sound"].collidepoint(pos):
                self.save["sound"] = not self.save["sound"]
                persist_save(self.save)
            elif self.set_btns["weather"].collidepoint(pos):
                self.save["weather"] = not self.save["weather"]
                persist_save(self.save)
            elif self.set_btns["touch_ui"].collidepoint(pos):
                self.save["touch_ui"] = not self.save["touch_ui"]
                persist_save(self.save)
            elif self.set_btns["back"].collidepoint(pos):
                self.state = "MENU"
        elif self.state == "PAUSE":
            if self.pause_btns["resume"].collidepoint(pos):
                self.state = "PLAY"
            elif self.pause_btns["menu"].collidepoint(pos):
                self.state = "MENU"
        elif self.state == "GAMEOVER":
            if self.over_btns["retry"].collidepoint(pos):
                self.reset_run()
                self.state = "PLAY"
            elif self.over_btns["menu"].collidepoint(pos):
                self.state = "MENU"

    def run(self):
        running = True
        while running:
            dt = min(0.05, self.clock.tick(FPS) / 1000.0)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        if self.state == "PLAY":
                            self.state = "PAUSE"
                        elif self.state == "PAUSE":
                            self.state = "PLAY"
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if self.state == "PLAY" and self.save["touch_ui"]:
                        for key, rect in self.touch_rects.items():
                            if rect.collidepoint(event.pos):
                                self.touch_state[key] = True
                    else:
                        self.handle_click(event.pos)
                elif event.type == pygame.MOUSEBUTTONUP:
                    for key in self.touch_state:
                        self.touch_state[key] = False

            self.update(dt)

            if self.state == "MENU":
                self.draw_menu()
            elif self.state == "PLAY":
                self.draw_world()
                self.draw_hud()
            elif self.state == "SHOP":
                self.draw_shop(only_owned=False)
            elif self.state == "GARAGE":
                self.draw_shop(only_owned=True)
            elif self.state == "SETTINGS":
                self.draw_settings()
            elif self.state == "PAUSE":
                self.draw_pause()
            elif self.state == "GAMEOVER":
                self.draw_gameover()

            pygame.display.flip()

        persist_save(self.save)
        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    MotoWheelieGame().run()
