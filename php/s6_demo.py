"""§6.6.1. Run Compilation A and compare logical clocks with the §5 tape."""

from .s5_2_operations import compile_circuit


def tape_timing(circuit):
    """Count the reset lap and all scheduled issue slots, including idles.

    The two layouts have different logical clocks. Neither count prices a
    physical gadget, and the tape count omits the final pipeline drain.
    Only build the sparse tape schedule, which can span millions of ticks.
    """
    try:
        tape = compile_circuit(circuit, max_ops=100_000)
    except ValueError:
        # A grid trace remains useful even when compiling the corresponding
        # long tape would exceed the comparison budget.
        return dict(tape_ticks=None, tape_setup=None)
    return dict(tape_ticks=tape.ticks, tape_setup=tape.width, tape_drain=tape.width - 1,
                tape_routing_swaps=len(tape.routes))


def simulate_grid(circuit, *, side=3, slots=None, seed=0, levels=None, **physical):
    """Bound the live grid trace in the same worker as the encoded ring."""
    from .experiments import grid_experiment

    if type(side) is not int or not 2 <= side <= 6:
        raise ValueError("Select a grid side from 2 to 6.")
    minimum = max(2 * (side - 1).bit_length(), -(-circuit.n // side**2))
    if slots is None:
        slots = minimum
    if type(slots) is not int or not minimum <= slots <= 64:
        if minimum > 64:
            raise ValueError("This circuit needs more than 64 slots per cell. "
                             "Try a larger grid or run it in the CLI.")
        raise ValueError(f"Use {minimum} to 64 slots per cell for this circuit and grid.")
    if levels is not None:
        from .s6_5_encoded import encoded_grid
        return encoded_grid(circuit, side=side, slots=slots, seed=seed, levels=levels,
                            max_visits=100_000, max_events=25_000, browser=True, **physical)
    return grid_experiment(circuit, trace=True, side=side, slots=slots, seed=seed,
                           max_events=25_000)
