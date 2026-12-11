"""Exercise supported orbitize return signatures independently of its version."""
import pytest

import whereistheplanet.whereistheplanet as witp


@pytest.fixture(params=[3, 4], ids=['three-outputs', 'four-outputs'])
def calc_orbit_outputs(monkeypatch, request):
    calc_orbit = witp.kepler.calc_orbit

    def compatible_calc_orbit(*args, **kwargs):
        positions = calc_orbit(*args, **kwargs)[:3]
        return positions if request.param == 3 else (*positions, object())

    monkeypatch.setattr(witp.kepler, 'calc_orbit', compatible_calc_orbit)
    return request.param
