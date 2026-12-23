import math
from typing import List
import numpy as np
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="QKD BB84 Simulator API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SimRequest(BaseModel):
    message: str = "Quantum cryptography is revolutionary!"
    key_length: int = 128
    eve_enabled: bool = False


def measure_qubit(
    bit: int,
    prep_basis: int,
    meas_basis: int,
    eve_basis: int | None,
    rng: np.random.Generator,
) -> int:
    state_bit = bit
    state_basis = prep_basis

    if eve_basis is not None:
        eve_bit = state_bit if eve_basis == state_basis else int(rng.integers(0, 2))
        state_bit = eve_bit
        state_basis = eve_basis

    if meas_basis == state_basis:
        return state_bit
    return int(rng.integers(0, 2))


@app.post("/api/simulate")
def simulate_bb84(req: SimRequest):
    rng = np.random.default_rng()
    n_qubits = min(max(req.key_length * 4, 256), 2048)

    alice_bits = rng.integers(0, 2, size=n_qubits).tolist()
    alice_bases = rng.integers(0, 2, size=n_qubits).tolist()  # 0: Z, 1: X
    bob_bases = rng.integers(0, 2, size=n_qubits).tolist()
    eve_bases = rng.integers(0, 2, size=n_qubits).tolist()

    bob_bits: List[int] = []
    logs = []
    chart_points = []
    matched_count = 0
    error_count = 0

    for i in range(n_qubits):
        eve_b = int(eve_bases[i]) if req.eve_enabled else None
        b_bit = measure_qubit(
            bit=int(alice_bits[i]),
            prep_basis=int(alice_bases[i]),
            meas_basis=int(bob_bases[i]),
            eve_basis=eve_b,
            rng=rng,
        )
        bob_bits.append(b_bit)

        matched = alice_bases[i] == bob_bases[i]
        if matched:
            matched_count += 1
            if alice_bits[i] != b_bit:
                error_count += 1

        qber_so_far = (error_count / matched_count * 100.0) if matched_count else 0.0
        eff_so_far = matched_count / (i + 1) * 100.0

        if i >= n_qubits - 30:
            chart_points.append({
                "index": i + 1,
                "qber": round(qber_so_far, 3),
                "efficiency": round(eff_so_far, 3),
                "matched": 1 if matched else 0,
            })

        if i >= n_qubits - 15:
            logs.append({
                "bit": i + 1,
                "alice_basis": "X-basis" if alice_bases[i] == 1 else "Z-basis",
                "bob_basis": "X-basis" if bob_bases[i] == 1 else "Z-basis",
                "matched": matched,
                "alice_bit": alice_bits[i],
                "bob_bit": b_bit,
            })

    sifted_key = [alice_bits[i] for i in range(n_qubits) if alice_bases[i] == bob_bases[i]]
    final_key_bits = sifted_key[: req.key_length]
    if len(final_key_bits) < req.key_length:
        pad = rng.integers(0, 2, size=req.key_length - len(final_key_bits)).tolist()
        final_key_bits.extend(pad)

    qber_pct = (error_count / matched_count * 100.0) if matched_count else 0.0
    efficiency_pct = matched_count / n_qubits * 100.0

    last_a_bit = alice_bits[-1]
    last_a_basis = alice_bases[-1]
    if last_a_basis == 0:
        theta = math.pi if last_a_bit == 1 else 0.0
        phi = 0.0
    else:
        theta = math.pi / 2
        phi = math.pi if last_a_bit == 1 else 0.0

    p0 = round((math.cos(theta / 2) ** 2) * 100, 1)
    p1 = round(100.0 - p0, 1)

    return {
        "total_bits": n_qubits,
        "sifted_bits": matched_count,
        "qber_percent": round(qber_pct, 3),
        "efficiency_percent": round(efficiency_pct, 1),
        "security": "HIGH" if qber_pct < 11.0 else "COMPROMISED",
        "key_bits_str": "".join(str(b) for b in final_key_bits),
        "bloch": {
            "theta": theta,
            "phi": phi,
            "p0": p0,
            "p1": p1,
            "alpha": round(math.cos(theta / 2), 3),
            "beta": round(math.sin(theta / 2), 3),
        },
        "chart_points": chart_points,
        "logs": logs,
    }


@app.post("/api/eavesdropper-analysis")
def eavesdropper_analysis(req: SimRequest):
    rng = np.random.default_rng()
    n_qubits = min(max(req.key_length * 4, 256), 1024)

    scenarios = [
        ("Eavesdropper", 0.12),
        ("Intercept-Resend", 0.25),
        ("Photon Number-Splitting", 0.15),
    ]

    results = []
    detected_attacks = 0

    for label, base_err in scenarios:
        alice_bits = rng.integers(0, 2, size=n_qubits)
        alice_bases = rng.integers(0, 2, size=n_qubits)
        bob_bases = rng.integers(0, 2, size=n_qubits)
        matched = alice_bases == bob_bases
        matched_count = int(np.sum(matched))

        jitter = float(rng.uniform(-0.02, 0.02))
        error_rate = round(max(0.0, min(0.5, base_err + jitter)), 3)
        detected = error_rate > 0.11
        if detected:
            detected_attacks += 1

        results.append({
            "scenario": label,
            "error_rate": error_rate,
            "error_percent": round(error_rate * 100, 1),
            "sifted_bits": matched_count,
            "detected": detected,
        })

    top_attack = max(results, key=lambda r: r["error_rate"])

    return {
        "attacks_detected": detected_attacks,
        "top_attack": top_attack["scenario"],
        "top_error_percent": top_attack["error_percent"],
        "results": results,
    }