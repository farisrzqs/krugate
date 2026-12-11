"""units.py — the unit ledger (krugate/units.py).

Every quantity the solver uses is registered with (value, unit, source,
downstream use). The ledger converts to SI on registration and flags a
contradiction when the same physical quantity is later used with an
incompatible unit or a value that disagrees beyond tolerance. Unit errors
are a named rubric failure mode ("unit errors") — they are cheap to catch
in code and expensive to catch by re-reading.

Conversions are exact factors to the SI base shown. Only the units that
appear in structural / civil / electrical / mechanical task families are
listed; an unknown unit is NOT guessed — it is recorded as UNVERIFIED and
blocks `done` until a source line is attached.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# unit -> (dimension, factor to SI base, SI unit label)
CONVERSIONS = {
    # length (SI: m)
    "m": ("length", 1.0, "m"), "mm": ("length", 0.001, "m"),
    "cm": ("length", 0.01, "m"), "km": ("length", 1000.0, "m"),
    "ft": ("length", 0.3048, "m"), "in": ("length", 0.0254, "m"),
    # mass (SI: kg)
    "kg": ("mass", 1.0, "kg"), "g": ("mass", 0.001, "kg"),
    "t": ("mass", 1000.0, "kg"), "lb": ("mass", 0.45359237, "kg"),
    "kip": ("mass", 453.59237, "kg"),
    # force (SI: N) — note: kip as force is handled by callers as kips-force;
    # here "kip" is mass; force-kips must be written "kips".
    "N": ("force", 1.0, "N"), "kN": ("force", 1000.0, "N"),
    "lbf": ("force", 4.4482216152605, "N"), "kips": ("force", 4448.2216152605, "N"),
    # pressure / stress (SI: Pa)
    "Pa": ("pressure", 1.0, "Pa"), "kPa": ("pressure", 1000.0, "Pa"),
    "MPa": ("pressure", 1e6, "Pa"), "psi": ("pressure", 6894.757293168, "Pa"),
    "ksi": ("pressure", 6894757.293168, "Pa"),
    # energy (SI: J)
    "J": ("energy", 1.0, "J"), "kJ": ("energy", 1000.0, "J"),
    "kWh": ("energy", 3.6e6, "J"), "Btu": ("energy", 1055.05585262, "J"),
    # power (SI: W)
    "W": ("power", 1.0, "W"), "kW": ("power", 1000.0, "W"),
    "MW": ("power", 1e6, "W"), "hp": ("power", 745.699872, "W"),
    # electric current / voltage (SI: A, V)
    "A": ("current", 1.0, "A"), "V": ("voltage", 1.0, "V"),
    "kV": ("voltage", 1000.0, "V"),
    # temperature differences (SI: K); absolute temperatures are NOT converted
    # here — a bare "degC" value without a stated reference is UNVERIFIED.
    "K": ("temperature", 1.0, "K"),
    # angle (SI: rad)
    "rad": ("angle", 1.0, "rad"), "deg": ("angle", 0.017453292519943295, "rad"),
    # area / volume (SI: m2, m3)
    "m2": ("area", 1.0, "m2"), "ft2": ("area", 0.09290304, "m2"),
    "m3": ("volume", 1.0, "m3"), "L": ("volume", 0.001, "m3"),
    "ft3": ("volume", 0.028316846592, "m3"),
}

# Compound units the ledger accepts verbatim (checked dimensionally by hand
# at registration time, not derived): load per length / per area.
COMPOUND_OK = {"kN/m", "kN/m2", "kPa", "psf", "N/m", "N/m2", "lb/ft", "lb/ft2"}


@dataclass
class Quantity:
    name: str
    value_si: float
    unit: str
    dimension: str
    source: str       # digest line / file that states it
    used_in: str = ""  # downstream deliverable that consumes it


@dataclass
class UnitLedger:
    quantities: dict = field(default_factory=dict)   # name -> Quantity
    unverified: list = field(default_factory=list)   # (name, unit, reason)
    contradictions: list = field(default_factory=list)

    def register(self, name: str, value: float, unit: str,
                 source: str, used_in: str = "", rel_tol: float = 1e-6) -> bool:
        """Register a quantity. Returns True when accepted, False when it
        contradicts an earlier registration or the unit is unknown."""
        if unit in COMPOUND_OK and unit not in CONVERSIONS:
            # Compound units are stored as-is; dimensional check is the
            # caller's job and the source line is mandatory.
            if not source:
                self.unverified.append((name, unit, "compound unit without source"))
                return False
            self.quantities[name] = Quantity(name, value, unit, "compound",
                                             source, used_in)
            return True
        conv = CONVERSIONS.get(unit)
        if conv is None:
            self.unverified.append((name, unit, "unknown unit — never guessed"))
            return False
        dim, factor, _si = conv
        value_si = value * factor
        prev = self.quantities.get(name)
        if prev is not None:
            if prev.dimension != dim:
                self.contradictions.append(
                    f"{name}: {prev.value_si} {prev.unit} ({prev.dimension}) "
                    f"vs {value} {unit} ({dim}) — dimension changed")
                return False
            denom = max(abs(prev.value_si), abs(value_si), 1e-12)
            if abs(prev.value_si - value_si) / denom > rel_tol:
                self.contradictions.append(
                    f"{name}: {prev.value_si} SI (from {prev.source}) vs "
                    f"{value_si} SI (from {source}) — same name, different value")
                return False
            return True  # consistent re-registration
        self.quantities[name] = Quantity(name, value_si, unit, dim, source, used_in)
        return True

    def check_done(self) -> list:
        """Gate: non-empty means `done` is blocked. Returns blocking reasons."""
        reasons = []
        for name, unit, why in self.unverified:
            reasons.append(f"unverified quantity {name} [{unit}]: {why}")
        reasons.extend(self.contradictions)
        return reasons
