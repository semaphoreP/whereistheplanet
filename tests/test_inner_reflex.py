"""A stellar inner companion must contribute to its own relative orbit mass."""
import numpy as np
import pytest
from astropy import constants, units

import whereistheplanet.whereistheplanet as witp


def test_stellar_inner_reflex_matches_circular_two_body_solution(monkeypatch, calc_orbit_outputs):
    # Face-on circular orbits have an analytic sky projection, so this
    # regression does not reuse the application's Kepler solver. Vary the
    # inner mass across posterior rows to exercise sample-dependent masses.
    post = np.zeros((3, 16))
    post[:, 0], post[:, 6], post[:, 12] = 1., 12., 50.
    post[:, 13], post[:, 14], post[:, 15] = [.5, 1., 1.5], .05, 1.
    inner_mass, outer_mass, star_mass = post[:, 13:].T
    ref, elapsed = 58849., 100.

    def circular_position(a_au, total_mass_msun):
        period = (2*np.pi*np.sqrt((a_au*units.au)**3 /
                  (constants.G*total_mass_msun*units.Msun))).to_value(units.day)
        phase = 2*np.pi*elapsed/period
        return 50*a_au*np.sin(phase), 50*a_au*np.cos(phase)

    outer_ra, outer_dec = circular_position(12., star_mass+inner_mass+outer_mass)
    inner_ra, inner_dec = circular_position(1., star_mass+inner_mass)
    fraction = inner_mass/(star_mass+inner_mass)
    ra, dec = outer_ra+fraction*inner_ra, outer_dec+fraction*inner_dec
    expected = [(np.median(value), np.std(value)) for value in
                (ra, dec, np.hypot(ra, dec), np.degrees(np.arctan2(ra, dec)) % 360)]
    monkeypatch.setitem(witp.multi_dict, '_stellar_inner_reflex', (1, 2))
    actual = witp.print_prediction('_stellar_inner_reflex', ref+elapsed, post, ref)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-6)


def test_reflex_hierarchy_is_decided_per_posterior_draw(monkeypatch):
    # Body 2 is the outer object in row 0 and the inner one in row 1.
    # The exact circular solution checks both enclosed mass and masking
    # of the extra stellar-reflex displacement.
    post = np.zeros((2, 16))
    post[:, 0], post[:, 6], post[:, 12] = [1., 12.], [12., 1.], 50.
    post[:, 13], post[:, 14], post[:, 15] = .5, .05, 1.
    ref, elapsed = 58849., 100.

    def circular(a, mass):
        period = (2*np.pi*np.sqrt((a*units.au)**3 /
                  (constants.G*mass*units.Msun))).to_value(units.day)
        phase = 2*np.pi*elapsed/period
        return 50*a*np.sin(phase), 50*a*np.cos(phase)

    ra0, dec0 = circular(12., 1.55)
    ira, idec = circular(1., 1.5)
    ra1, dec1 = circular(1., 1.05)
    ra, dec = np.array([ra0+ira/3, ra1]), np.array([dec0+idec/3, dec1])
    monkeypatch.setitem(witp.multi_dict, '_crossing_hierarchy', (1, 2))
    actual = witp.print_prediction('_crossing_hierarchy', ref+elapsed, post, ref)
    np.testing.assert_allclose(actual[:3], [(np.median(x), np.std(x)) for x in
                                          (ra, dec, np.hypot(ra, dec))], atol=1e-6, rtol=0)


@pytest.mark.parametrize('epochs', [58949., np.array([58949., 58950.])],
                         ids=['scalar-epoch', 'vector-epochs'])
@pytest.mark.parametrize('joint_fit', [False, True], ids=['single', 'inner-reflex'])
def test_propagation_preserves_ra_dec_and_nonzero_rv(
        monkeypatch, calc_orbit_outputs, epochs, joint_fit):
    post = np.zeros((2, 16 if joint_fit else 8))
    post[:, 0] = 1. if joint_fit else 12.
    name = '_return_values'
    if joint_fit:
        post[:, 6], post[:, 12] = 12., 50.
        post[:, 13], post[:, 14], post[:, 15] = [.5, 1.], .05, 1.
        monkeypatch.setitem(witp.multi_dict, name, (1, 2))
    else:
        post[:, 6], post[:, 7] = 50., 1.

    shape = (2,) if np.ndim(epochs) == 0 else (len(epochs), 2)
    values = np.arange(np.prod(shape), dtype=float).reshape(shape)+1
    primary = tuple(values+offset for offset in (0, 10, 20))
    inner = tuple(values+offset for offset in (30, 40, 50))
    calls = []

    def calc_orbit(date_mjd, sma, *args, **kwargs):
        calls.append(sma[0])
        outputs = tuple(value.copy() for value in (primary if sma[0] == 12. else inner))
        return outputs if calc_orbit_outputs == 3 else (*outputs, object())

    monkeypatch.setattr(witp.kepler, 'calc_orbit', calc_orbit)
    actual = witp._propagate_orbits(name, epochs, post, 58849.)
    expected = tuple(outer+np.array([1/3, 1/2])*inside
                     for outer, inside in zip(primary, inner)) if joint_fit else primary
    assert len(actual) == 3
    assert calls == ([12., 1.] if joint_fit else [12.])
    for result, value in zip(actual, expected):
        assert result.shape == shape
        np.testing.assert_allclose(result, value)
