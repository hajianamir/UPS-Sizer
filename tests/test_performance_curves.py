import pytest
from pydantic import ValidationError
from phylax.core.performance import UPSPerformance, assess_performance, check_overload
from phylax.core.ups import overload_capability, pulse_characteristics
from phylax.validation.rules import validate_configuration
from phylax.diagrams.curves import discharge_curve_figure, charge_curve_figure
from matplotlib import pyplot as plt

# Synthetic data for software behavior only, not a real manufacturer's product.
DATA = dict(manufacturer='Synthetic', model='Test only', evidence='Synthetic test data',
            conditions='Synthetic conditions', rating_kva=100.,
            points=[dict(load_percent=50., efficiency=.95, input_power_factor=.99, input_thdi_percent=3.)],
            overload_points=[dict(load_percent=150., duration_seconds=60.)])


def test_performance_exact_datum_and_energy():
    product = UPSPerformance(**DATA)
    result = assess_performance(product, load_kva=50, output_power_factor=.9, annual_hours=1000, conditions_match=True)
    assert result['output_kw'] == 45
    assert result['annual_loss_kwh'] == pytest.approx((45/.95-45)*1000)
    assert result['input_thdi_percent'] == 3
    with pytest.raises(ValueError, match='matching manufacturer'):
        assess_performance(product, load_kva=51, output_power_factor=.9, annual_hours=1000, conditions_match=True)
    with pytest.raises(ValueError, match='conditions'):
        assess_performance(product, load_kva=50, output_power_factor=.9, annual_hours=1000, conditions_match=False)


def test_performance_screen_checks_optional_active_power_rating():
    with pytest.raises(ValidationError, match="rated kW cannot exceed rated kVA"):
        UPSPerformance(**(DATA | {"rating_kw": 101.0}))
    product = UPSPerformance(**(DATA | {"rating_kw": 40.0}))
    with pytest.raises(ValueError, match="nominal kW rating"):
        assess_performance(product, load_kva=50, output_power_factor=.9,
                           annual_hours=1000, conditions_match=True)
    under_kw = UPSPerformance(**(DATA | {"rating_kw": 50.0}))
    result = assess_performance(under_kw, load_kva=50, output_power_factor=.9,
                                annual_hours=1000, conditions_match=True)
    assert result["load_kw_percent"] == pytest.approx(90)
    assert result["output_kw_rating"] == 50


def test_overload_requires_matching_point_and_conditions():
    product = UPSPerformance(**DATA)
    assert check_overload(product, load_percent=150, duration_seconds=60, conditions_match=True)['status'] == 'within_published_duration'
    assert check_overload(product, load_percent=150, duration_seconds=61, conditions_match=True)['status'] == 'exceeds_published_duration'
    assert check_overload(product, load_percent=149, duration_seconds=60, conditions_match=True)['status'] == 'unknown'
    assert check_overload(product, load_percent=150, duration_seconds=60, conditions_match=False)['status'] == 'unknown'
    with pytest.raises(ValueError):
        overload_capability(True, True)


def test_invalid_ratings_and_pulse():
    with pytest.raises(ValidationError):
        UPSPerformance(**(DATA | {'points': DATA['points'] * 2}))
    with pytest.raises(ValidationError):
        UPSPerformance(**(DATA | {'rating_kva': float('nan')}))
    with pytest.raises(ValueError):
        pulse_characteristics(7)
    assert 'assumption' in pulse_characteristics(18)['warning']


def test_no_fabricated_voltage_curves():
    with pytest.raises(ValueError, match='discharge voltage points'):
        discharge_curve_figure(1000, 240, 2)
    with pytest.raises(ValueError, match='charge voltage points'):
        charge_curve_figure(240)
    with pytest.raises(ValueError, match='source'):
        discharge_curve_figure(1000, 240, 2, voltage_points=[(0, 250), (120, 210)])
    with pytest.raises(ValueError, match='strictly increasing'):
        discharge_curve_figure(1000, 240, 2, voltage_points=[(0, 250), (0, 210)], source='test')
    fig = discharge_curve_figure(1000, 240, 2, voltage_points=[(0, 250), (120, 210)], source='synthetic')
    assert list(fig.axes[0].lines[0].get_ydata()) == [250, 210]
    assert list(fig.axes[0].lines[1].get_xdata()) == [120, 120]
    plt.close(fig)
    fig = charge_curve_figure(240, voltage_points=[(0, 220), (12, 270)], source='synthetic')
    plt.close(fig)


def test_config_requires_product_window_and_no_fabricated_overload():
    cfg = dict(kva=10, input_voltage=230, output_voltage=230, autonomy_hours=1,
               battery_string_voltage=240, post_failure_load_pct=110)
    errors, _ = validate_configuration(cfg)
    assert any('window is required' in e for e in errors)
    assert any('overload' in e for e in errors)
