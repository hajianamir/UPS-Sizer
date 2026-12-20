import math
import pytest
from phylax.core.battery import ieee485_section_sizing, peukert_effective_capacity


def test_peukert_matches_rated_and_constant_current_law():
    c, h, k, t = 100, 10, 1.2, 1
    assert peukert_effective_capacity(c, h, h, k) == pytest.approx(c)
    ah = peukert_effective_capacity(c, h, t, k)
    assert ((ah / t) ** k) * t == pytest.approx((c / h) ** k * h)
    assert ah < c


@pytest.mark.parametrize('args', [(100, 0, 1, 1.2), (100, 10, 0, 1.2), (100, 10, 1, .9), (math.nan, 10, 1, 1.2)])
def test_peukert_rejects_invalid_inputs(args):
    with pytest.raises(ValueError):
        peukert_effective_capacity(*args)


def test_governing_section_with_rising_and_falling_current():
    # Three one-hour periods: 100, 200, then 50 A.
    # Section capacities: 100*1.2=120; 100*2.2+100*1.2=340;
    # 100*3.2+100*2.2-150*1.2=360 Ah.
    result = ieee485_section_sizing([{'current_a': x, 'duration_h': 1} for x in (100, 200, 50)],
                                     {1: 1.2, 2: 2.2, 3: 3.2}, temperature_factor=1.1)
    assert [s['uncorrected_ah'] for s in result['sections']] == pytest.approx([120, 340, 360])
    assert result['governing_section'] == 3
    assert result['required_ah'] == pytest.approx(360 * 1.1 * 1.1 * 1.25)
    assert result['sections'][2]['contributions'][2]['current_change_a'] == -150


def test_governing_section_can_be_before_last():
    result = ieee485_section_sizing([{'current_a': 100, 'duration_h': 1}, {'current_a': 0, 'duration_h': 1}],
                                    {1: 1, 2: 1.5}, temperature_factor=1)
    assert result['governing_section'] == 1
    assert result['uncorrected_ah'] == 100


def test_missing_factor_is_error_not_interpolated():
    with pytest.raises(ValueError, match='manufacturer Kt'):
        ieee485_section_sizing([{'current_a': 10, 'duration_h': 1}, {'current_a': 20, 'duration_h': 1}],
                               {1: 1}, temperature_factor=1)


def test_manufacturer_kt_factors_must_not_decrease_with_duration():
    with pytest.raises(ValueError, match="Kt factors must be nondecreasing"):
        ieee485_section_sizing([{"current_a": 10, "duration_h": 1}],
                               {1: 2.0, 2: 1.9}, temperature_factor=1)


@pytest.mark.parametrize('sections,factors,temp', [([], {1: 1}, 1), ([{'current_a': -1, 'duration_h': 1}], {1: 1}, 1), ([{'current_a': 1, 'duration_h': 0}], {1: 1}, 1), ([{'current_a': 1, 'duration_h': 1}], {1: 0}, 1), ([{'current_a': 1, 'duration_h': 1}], {1: 1}, 0)])
def test_invalid_duty_cycle_rejected(sections, factors, temp):
    with pytest.raises(ValueError):
        ieee485_section_sizing(sections, factors, temperature_factor=temp)
