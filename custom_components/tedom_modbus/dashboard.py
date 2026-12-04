"""Předpřipravený dashboard "Kogenerace" – jedna záložka pro každou jednotku.

Entity se dohledávají v registru podle unique_id, takže dashboard sedí i tehdy,
když HA dal entitám ID s příponou (_2, _3). Chybějící nebo vypnuté entity se vynechají.
"""
from __future__ import annotations

import logging
from pathlib import Path

import yaml

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, GEN_TYPE_SYNC

_LOGGER = logging.getLogger(__name__)

DASHBOARD_URL = "tedom-kogenerace"
DASHBOARD_TITLE = "Kogenerace"
FALLBACK_FILE = "tedom_kogenerace_dashboard.yaml"

# Prvek šablony -> (platforma, klíč entity v integraci, entita plánovače?)
ENTITIES = {
    "stav_motoru": ("sensor", "engine_state"), "stav_jistice": ("sensor", "breaker_state"),
    "rezim": ("select", "mode_selector"), "poz_vykon": ("number", "req_power"),
    "poz_teplota": ("number", "req_temp"), "start": ("button", "cmd_engine_start"),
    "stop": ("button", "cmd_engine_stop"), "reset": ("button", "cmd_fault_reset"),
    "vykon": ("sensor", "p_gen_total"), "otacky": ("sensor", "rpm"), "zatez": ("sensor", "p_load"),
    "sit": ("sensor", "p_mains"), "ucinik": ("sensor", "power_factor"),
    "jmenovity": ("sensor", "nominal_power"), "energie": ("sensor", "active_energy"),
    "f_gen": ("sensor", "gen_freq"), "f_sit": ("sensor", "mains_freq"),
    "u_gen1": ("sensor", "ugen_l1_n"), "u_gen2": ("sensor", "ugen_l2_n"), "u_gen3": ("sensor", "ugen_l3_n"),
    "i_gen1": ("sensor", "igen_l1"), "i_gen2": ("sensor", "igen_l2"), "i_gen3": ("sensor", "igen_l3"),
    "u_sit1": ("sensor", "umains_l1_n"), "u_sit2": ("sensor", "umains_l2_n"), "u_sit3": ("sensor", "umains_l3_n"),
    "styk_gen": ("sensor", "gcb_output"), "styk_gen_zv": ("sensor", "gcb_feedback"),
    "styk_sit_zv": ("sensor", "mcb_feedback"), "nadproud": ("sensor", "overcurrent"),
    "t_voda": ("sensor", "water_temp"), "t_sek": ("sensor", "water_temp_sec"),
    "t_s1": ("sensor", "temp_section_1"), "t_s2": ("sensor", "temp_section_2"),
    "tlak_oleje": ("sensor", "oil_pressure"), "hladina_oleje": ("sensor", "oil_level"),
    "lambda_": ("sensor", "lambda_mv"), "ventil": ("sensor", "fuel_valve"),
    "cerpadlo": ("sensor", "pump_parallel"), "baterie": ("sensor", "battery_volts"),
    "poruchy_ecu": ("sensor", "ecu_fault_count"), "ecu_cervena": ("sensor", "ecu_red"),
    "ecu_zluta": ("sensor", "ecu_yellow"), "vystraha": ("sensor", "warning"),
    "centralni_stop": ("sensor", "emergency_stop"), "ext_start": ("sensor", "ext_start_stop"),
    "hav_stopy": ("sensor", "emergency_stops"), "motohodiny": ("sensor", "run_hours"),
    "servis": ("sensor", "service_time"), "starty": ("sensor", "starts_count"),
    "casovac": ("sensor", "timer_value"),
    # synchronní generátor
    "jalovy": ("sensor", "q_gen_total"), "zdanlivy": ("sensor", "s_gen_total"),
    "p1": ("sensor", "p_gen_l1"), "p2": ("sensor", "p_gen_l2"), "p3": ("sensor", "p_gen_l3"),
    "u12": ("sensor", "ugen_l1_l2"), "u23": ("sensor", "ugen_l2_l3"), "u31": ("sensor", "ugen_l3_l1"),
    "skluz": ("sensor", "sync_slip"), "uhel": ("sensor", "sync_angle"), "vektor": ("sensor", "sync_vector_shift"),
    "reg_ot": ("sensor", "speed_gov_output"), "avr": ("sensor", "avr_output"),
    "rizeni": ("sensor", "power_control_mode"), "ucinik_zad": ("sensor", "pf_setpoint"),
    "ostrov": ("sensor", "island_enabled"),
}
PLANNER = {
    "p_bezet": ("binary_sensor", "run_now"), "p_dalsi": ("sensor", "next_start"),
    "p_rezim": ("select", "mode"), "p_strategie": ("select", "strategy"),
    "p_dnes": ("sensor", "today"), "p_zitra": ("sensor", "tomorrow"),
    "p_starty": ("number", "runs"), "p_bloky": ("number", "blocks"), "p_cena": ("number", "penalty"),
    "p_vykon": ("number", "power_kw"), "p_od": ("time", "window_from"), "p_do": ("time", "window_to"),
    "p_zaporna": ("switch", "no_negative"), "p_t_plny": ("number", "temp_cold"),
    "p_t_bez": ("number", "temp_warm"), "p_t_pojistka": ("number", "temp_safety"),
    "p_zitrek": ("button", "recompute_tomorrow"), "p_dnesek": ("button", "recompute_today"),
}


def _resolve(hass: HomeAssistant, hub) -> dict[str, str]:
    """Prvek šablony -> skutečné entity_id (jen existující a zapnuté entity)."""
    registry = er.async_get(hass)
    found = {}
    for item, (platform, key) in {**ENTITIES, **PLANNER}.items():
        unique_id = (f"{hub._name}_plan_{key}" if item in PLANNER else f"{hub._name}_{key}").lower()
        entity_id = registry.async_get_entity_id(platform, DOMAIN, unique_id)
        entry = registry.async_get(entity_id) if entity_id else None
        if entry and not entry.disabled_by:
            found[item] = entity_id
    return found


def _unit_view(hass: HomeAssistant, hub, index: int) -> dict:
    E = _resolve(hass, hub)
    has = E.__contains__

    def tile(key, name, icon, cols=None, color=None, **extra):
        if not has(key):
            return None
        t = {"type": "tile", "entity": E[key], "name": name, "icon": icon}
        if color:
            t["color"] = color
        if cols:
            t["grid_options"] = {"columns": cols}
        t.update(extra)
        return t

    def num(key, name, icon, cols=None, vis=None):
        t = tile(key, name, icon, cols, features=[{"type": "numeric-input", "style": "buttons"}])
        if t and vis:
            t["visibility"] = vis
        return t

    def press(key, name, icon, color, text=None, cols=4):
        t = tile(key, name, icon, cols, color, hide_state=True)
        if t:
            t["tap_action"] = {"action": "perform-action", "perform_action": "button.press",
                               "target": {"entity_id": E[key]}}
            if text:
                t["tap_action"]["confirmation"] = {"text": text}
        return t

    def head(title, icon, badges=(), sub=False):
        h = {"type": "heading", "heading": title, "icon": icon}
        if sub:
            h["heading_style"] = "subtitle"
        b = [{"type": "entity", "entity": E[k], "show_state": True, "show_icon": i} for k, i in badges if has(k)]
        if b:
            h["badges"] = b
        return h

    def gauge(key, name, mx):
        return {"type": "gauge", "entity": E[key], "name": name, "min": 0, "max": mx} if has(key) else None

    def graph(title, items):
        ents = [{"entity": E[k], "name": n} for k, n in items if has(k)]
        return {"type": "history-graph", "title": title, "hours_to_show": 24,
                "grid_options": {"columns": 12}, "entities": ents} if ents else None

    def section(cards):
        cards = [c for c in cards if c]
        # jen nadpisy bez obsahu nemají smysl
        return {"type": "grid", "cards": cards} if any(c["type"] != "heading" for c in cards) else None

    l3 = lambda keys, names, icon: [tile(k, n, icon, 4) for k, n in zip(keys, names)]

    nominal = hub.data.get("nominal_power") or 0
    max_power = int(-(-float(nominal) * 1.1 // 10) * 10) if nominal else 100

    sections = [
        section([
            head("Ovládání", "mdi:tune-vertical", [("stav_motoru", True), ("stav_jistice", True)]),
            tile("rezim", "Režim stroje", "mdi:cog", 12, features=[{"type": "select-options"}]),
            num("poz_vykon", "Požadovaný výkon", "mdi:flash"),
            num("poz_teplota", "Požadovaná teplota", "mdi:thermometer"),
            press("start", "Start", "mdi:play-circle", "green", "Opravdu nastartovat motor?"),
            press("stop", "Stop", "mdi:stop-circle", "red", "Opravdu zastavit motor?"),
            press("reset", "Reset", "mdi:restart-alert", "orange", "Opravdu resetovat poruchy?"),
        ]),
    ]

    if has("p_rezim"):
        off = [{"condition": "state", "entity": E["p_rezim"], "state_not": "Vypnuto"}]
        temp = [{"condition": "state", "entity": E["p_rezim"], "state": "Podle teploty"}]
        def vis(t, v):
            if t:
                t["visibility"] = v
            return t
        sections.append(section([
            head("Plánovač podle spotu", "mdi:calendar-clock", [("p_bezet", True), ("p_dalsi", True)]),
            tile("p_rezim", "Režim plánovače", "mdi:calendar-sync", 12, features=[{"type": "select-options"}]),
            tile("p_dnes", "Plán dnes", "mdi:calendar-today", 6),
            tile("p_zitra", "Plán zítra", "mdi:calendar-arrow-right", 6),
            vis(tile("p_strategie", "Strategie", "mdi:chart-line", 12, features=[{"type": "select-options"}]), off),
            num("p_starty", "Počet startů", "mdi:counter", vis=off),
            num("p_bloky", "Bloky na běh (15 min)", "mdi:timer-sand", vis=off),
            num("p_cena", "Cena startu", "mdi:cash", vis=off),
            num("p_vykon", "Výkon pro výpočet", "mdi:lightning-bolt", vis=off),
            vis(tile("p_od", "Smí běžet od", "mdi:clock-start"), off),
            vis(tile("p_do", "Smí běžet do", "mdi:clock-end"), off),
            vis(tile("p_zaporna", "Nejet při záporné ceně", "mdi:cash-remove", 12, features=[{"type": "toggle"}]), off),
            num("p_t_plny", "Nádrž – plný běh pod", "mdi:thermometer-low", vis=temp),
            num("p_t_bez", "Nádrž – bez běhu nad", "mdi:thermometer-high", vis=temp),
            num("p_t_pojistka", "Pojistka max. teploty", "mdi:thermometer-alert", 12),
            press("p_zitrek", "Přepočítat zítřek", "mdi:calendar-refresh", "blue", cols=6),
            press("p_dnesek", "Přepočítat dnešek", "mdi:calendar-today", "blue",
                  "Přepočítat plán na zbytek dneška?", cols=6),
        ]))

    sections.append(section([
        head("Výkon", "mdi:lightning-bolt"),
        gauge("vykon", "Činný výkon", max_power), gauge("otacky", "Otáčky", 1800),
        tile("zatez", "Výkon zátěže", "mdi:home-lightning-bolt"),
        tile("sit", "Výkon ze sítě", "mdi:transmission-tower"),
        tile("ucinik", "Účiník", "mdi:angle-acute"),
        tile("jmenovity", "Jmenovitý výkon", "mdi:information-outline"),
        graph("Výkon 24 h", [("vykon", "Generátor"), ("zatez", "Zátěž"), ("sit", "Síť"), ("p_bezet", "Plán")]),
    ]))

    sections.append(section(
        [head("Generátor", "mdi:current-ac", [("f_gen", False)])]
        + l3(["u_gen1", "u_gen2", "u_gen3"], ["U L1", "U L2", "U L3"], "mdi:alpha-v-circle-outline")
        + l3(["i_gen1", "i_gen2", "i_gen3"], ["I L1", "I L2", "I L3"], "mdi:alpha-a-circle-outline")
        + [head("Síť", "mdi:transmission-tower", [("f_sit", False)], sub=True)]
        + l3(["u_sit1", "u_sit2", "u_sit3"], ["U L1", "U L2", "U L3"], "mdi:alpha-v-circle-outline")
        + [head("Stykače a jištění", "mdi:electric-switch", sub=True),
           tile("styk_gen", "Stykač generátoru", "mdi:electric-switch"),
           tile("styk_gen_zv", "Stykač gen. – ZV", "mdi:electric-switch-closed"),
           tile("styk_sit_zv", "Stykač sítě – ZV", "mdi:electric-switch-closed"),
           tile("nadproud", "Nadproud gen.", "mdi:flash-alert")]
    ))

    if hub.plugin.gen_type == GEN_TYPE_SYNC:
        sections.append(section(
            [head("Synchronní generátor", "mdi:sync", [("skluz", True), ("uhel", True)]),
             tile("jalovy", "Jalový výkon", "mdi:sine-wave"),
             tile("zdanlivy", "Zdánlivý výkon", "mdi:flash")]
            + l3(["p1", "p2", "p3"], ["P L1", "P L2", "P L3"], "mdi:lightning-bolt-outline")
            + l3(["u12", "u23", "u31"], ["U L1-L2", "U L2-L3", "U L3-L1"], "mdi:alpha-v-circle")
            + [head("Fázování se sítí", "mdi:sine-wave", sub=True),
               tile("skluz", "Skluz", "mdi:sine-wave", 4), tile("uhel", "Úhel fází", "mdi:angle-acute", 4),
               tile("vektor", "Vektorový skok", "mdi:vector-line", 4),
               head("Regulátory", "mdi:tune-variant", sub=True),
               tile("reg_ot", "Regulátor otáček", "mdi:speedometer"),
               tile("avr", "Regulátor napětí (AVR)", "mdi:tune-vertical"),
               head("Provoz se sítí", "mdi:transmission-tower-export", sub=True),
               tile("rizeni", "Řízení výkonu", "mdi:transmission-tower-export", 12),
               tile("ucinik_zad", "Žádaný účiník", "mdi:angle-acute"),
               tile("ostrov", "Ostrovní provoz", "mdi:island"),
               graph("Činný a jalový výkon 24 h", [("vykon", "Činný"), ("jalovy", "Jalový")])]
        ))

    sections.append(section([
        head("Motor a teploty", "mdi:engine-outline"),
        gauge("t_voda", "Teplota vody", 100), gauge("t_sek", "Sekundární voda", 100),
        tile("t_s1", "Teplota sekce 1", "mdi:thermometer"), tile("t_s2", "Teplota sekce 2", "mdi:thermometer"),
        tile("tlak_oleje", "Tlak oleje", "mdi:gauge"), tile("hladina_oleje", "Hladina oleje", "mdi:oil-level"),
        tile("lambda_", "Lambda", "mdi:lambda"), tile("ventil", "Ventil paliva", "mdi:valve"),
        tile("cerpadlo", "Čerpadlo paralel", "mdi:pump"), tile("baterie", "Baterie", "mdi:car-battery"),
        graph("Teploty 24 h", [("t_voda", "Voda"), ("t_sek", "Sekundár"), ("t_s1", "Sekce 1"), ("t_s2", "Sekce 2")]),
    ]))

    sections.append(section([
        head("Poruchy", "mdi:alert"),
        tile("poruchy_ecu", "Aktivní poruchy ECU", "mdi:alert-circle", 12, "red"),
        tile("ecu_cervena", "ECU červená", "mdi:alarm-light", None, "red"),
        tile("ecu_zluta", "ECU žlutá", "mdi:alarm-light", None, "amber"),
        tile("vystraha", "Výstraha", "mdi:alert", None, "amber"),
        tile("centralni_stop", "Centrální stop", "mdi:alert-octagon", None, "red"),
        tile("ext_start", "Externí start/stop", "mdi:power"),
        tile("hav_stopy", "Havarijní stopy", "mdi:car-brake-alert"),
        head("Servis a statistiky", "mdi:wrench", sub=True),
        tile("motohodiny", "Motohodiny", "mdi:timer-cog-outline"),
        tile("servis", "Do servisu", "mdi:calendar-clock"),
        tile("starty", "Počet startů", "mdi:counter"),
        tile("energie", "Vyrobeno", "mdi:lightning-bolt-circle"),
        tile("casovac", "Zbývá (časovač)", "mdi:timer-sand", 12),
    ]))

    path = "".join(c if c.isalnum() else "-" for c in str(hub._name).lower()).strip("-") or f"jednotka-{index}"
    return {
        "type": "sections", "title": f"Tedom {hub._name}", "path": f"tedom-{path}",
        "icon": "mdi:engine", "max_columns": 4,
        "sections": [s for s in sections if s],
    }


def build_dashboard(hass: HomeAssistant) -> dict:
    """Konfigurace celého dashboardu ze všech načtených jednotek."""
    hubs = [d["hub"] for d in hass.data.get(DOMAIN, {}).values() if isinstance(d, dict) and "hub" in d]
    hubs.sort(key=lambda h: str(h._name))
    return {"title": DASHBOARD_TITLE, "views": [_unit_view(hass, hub, i) for i, hub in enumerate(hubs, 1)]}


def _dashboards_collection(hass: HomeAssistant):
    """Kolekce dashboardů HA (není veřejné API – dostupná přes websocket příkaz seznamu)."""
    handlers = hass.data.get("websocket_api") or {}
    handler = (handlers.get("lovelace/dashboards/list") or (None,))[0]
    holder = getattr(handler, "__self__", None)
    return getattr(holder, "storage_collection", None)


async def async_create_dashboard(hass: HomeAssistant) -> str:
    """Vytvoří (nebo přepíše) dashboard Kogenerace. Vrátí URL nebo cestu k záložnímu souboru."""
    config = build_dashboard(hass)
    try:
        lovelace = hass.data["lovelace"]
        if DASHBOARD_URL not in lovelace.dashboards:
            collection = _dashboards_collection(hass)
            if collection is None:
                raise RuntimeError("kolekce dashboardů není dostupná")
            await collection.async_create_item({
                "url_path": DASHBOARD_URL, "title": DASHBOARD_TITLE, "icon": "mdi:engine",
                "show_in_sidebar": True, "require_admin": False,
            })
        await lovelace.dashboards[DASHBOARD_URL].async_save(config)
    except Exception as err:  # vnitřní API HA se může změnit – pak aspoň soubor
        _LOGGER.warning("Tedom: Dashboard se nepodařilo vytvořit automaticky (%s), ukládám YAML", err)
        path = Path(hass.config.path(FALLBACK_FILE))
        text = yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=200)
        await hass.async_add_executor_job(path.write_text, text, "utf-8")
        persistent_notification.async_create(
            hass,
            f"Dashboard se nepodařilo založit automaticky. Konfigurace je uložená v `{path}`.\n\n"
            "Založ prázdný dashboard (Nastavení → Řídicí panely → Přidat → Nový od začátku), "
            "otevři ho, tužka → ⋮ → Editor kódu a vlož obsah souboru.",
            title="Tedom: dashboard Kogenerace",
            notification_id="tedom_dashboard",
        )
        return str(path)

    persistent_notification.async_create(
        hass,
        f"Dashboard **{DASHBOARD_TITLE}** je připravený: [otevřít](/{DASHBOARD_URL}). "
        f"Obsahuje {len(config['views'])} jednotky/jednotek. Dalším stiskem tlačítka se přepíše "
        "na výchozí podobu (ruční úpravy se ztratí).",
        title="Tedom: dashboard Kogenerace",
        notification_id="tedom_dashboard",
    )
    return f"/{DASHBOARD_URL}"
