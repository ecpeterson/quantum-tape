"""Propagate the silent physical seed error to the actual distillation checks."""

import json

import numpy as np
import stim

from .walk_faults import _wire, slab
from .walk_program import tour


def seed_effect(d=5):
    """Inject on the raw qubit during its first idle, then enumerate both
    T branches for each position, assuming all other operations ideal."""
    site = (5 * (2 * d + 2) + d + 2, 1)
    q = _wire(d, site)
    c = slab(d, ("T", False, ""), 0.0001, 0.00001)
    marks = [i for i, op in enumerate(c) if op.name == "TICK"]
    if not any(
        op.name == "DEPOLARIZE1" and any(t.value == q for t in op.targets_copy())
        for op in c[marks[3] : marks[4]]
    ):
        raise ValueError("seed isn't idle here")
    fault = stim.Circuit(f"X_ERROR(1) {q}")
    experiment = c[: marks[4]].without_noise() + fault + c[marks[4] :].without_noise()
    ds, obs = experiment.compile_detector_sampler(seed=17).sample(16, separate_observables=True)
    if ds.any() or not obs[:, 10].all() or obs.sum() != 16:
        raise ValueError("fault no longer flips only the injection sign")
    masks = tour()
    # True exponent differs from ideal by ±2 on the affected parity.
    # Apply ideal frame, including the final X on the survivor. Work in
    # the zero-byproduct gauge, retaining both possible rotation signs.
    odd = np.array([[((x ^ 1) & m).bit_count() % 2 for x in range(32)] for m in masks])
    walsh = np.array([[(-1) ** (j & k).bit_count() for j in range(16)] for k in range(16)])
    omega = np.exp(1j * np.pi / 4)
    target = np.array([1, omega]) / np.sqrt(2)
    rows = []
    for k, mask in enumerate(masks):
        for request in (0, 1):
            exponent = odd.sum(axis=0) + (4 * request - 2) * odd[k]
            out = walsh @ (omega ** (exponent % 8)).reshape(16, 2) / np.sqrt(32 * 16)
            prob = np.sum(abs(out) ** 2, axis=1)
            fidelity = abs(np.vdot(target, out[0])) ** 2 / prob[0]
            expected = np.zeros(16)
            expected[[0, mask >> 1]] = 0.5
            np.testing.assert_allclose(prob, expected, atol=1e-14)
            np.testing.assert_allclose(fidelity, 1, atol=1e-14)
            rows.append(
                dict(
                    position=k + 1,
                    request_s=request,
                    nonzero_syndrome=mask >> 1,
                    acceptance=round(float(prob[0]), 12),
                    fidelity=round(float(fidelity), 12),
                )
            )
    return dict(d=d, site=site, qubit=q, observable=10, cases=rows)


if __name__ == "__main__":
    print(json.dumps(seed_effect(), indent=2))
