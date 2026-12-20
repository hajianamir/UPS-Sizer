import math
import pytest
from phylax.core.discharge import size_constant_power
from phylax.core.ups import input_current, output_current, suggest_frame_size
from phylax.core.ventilation import required_airflow, estimate_float_current
from phylax.core.charger import charger_check
from phylax.core.redundancy import modules_needed

# CSB HR1234W RA240531: per 12 V block at 25 C, to 1.67 V/cell.
TABLE = [{'runtime_minutes': 15, 'end_voltage_per_cell': 1.67, 'watts_per_block': 206},
         {'runtime_minutes': 30, 'end_voltage_per_cell': 1.67, 'watts_per_block': 119},
         {'runtime_minutes': 60, 'end_voltage_per_cell': 1.67, 'watts_per_block': 68.9}]
ARGS = dict(output_power_w=10000, inverter_efficiency=.9, runtime_minutes=30,
            blocks_per_string=40, cells_per_block=6, end_voltage_per_cell=1.67,
            max_charge_voltage_per_cell=2.35, inverter_min_dc_voltage=400,
            inverter_max_dc_voltage=600, manufacturer_table=TABLE,
            age_factor=1.25, temperature_factor=1, design_factor=1.1)

def test_manufacturer_constant_power_selects_parallel_strings():
    result = size_constant_power(**ARGS)
    assert result['battery_power_w'] == pytest.approx(10000/.9)
    assert result['parallel_strings'] == 4
    assert result['total_blocks'] == 160
    assert result['end_string_voltage_v'] == pytest.approx(400.8)
    assert result['max_charge_string_voltage_v'] == pytest.approx(564)

@pytest.mark.parametrize('changes, match', [({'runtime_minutes': 20}, 'manufacturer datum'),
 ({'runtime_minutes': 60 + 5e-10}, 'manufacturer datum'),
 ({'end_voltage_per_cell': 1.6700000005}, 'manufacturer datum'),
 ({'inverter_min_dc_voltage': 401}, 'below inverter'),
 ({'inverter_max_dc_voltage': 563}, 'exceeds inverter'),
 ({'temperature_factor': .9}, 'correction factors'),
 ({'manufacturer_table': TABLE + [TABLE[1]]}, 'manufacturer datum'),
 ({'inverter_efficiency': 1.1}, 'efficiency'), ({'blocks_per_string': 0}, 'positive integers')])
def test_manufacturer_sizing_rejects_unjustified_input(changes, match):
    with pytest.raises(ValueError, match=match):
        size_constant_power(**(ARGS | changes))

def test_apparent_power_current_not_divided_by_power_factor():
    assert output_current(10, 230, 1, .8) == pytest.approx(10000/230)
    assert output_current(10, 400, 3, .8) == pytest.approx(10000/(400*math.sqrt(3)))
    assert input_current(10, 230, 1, .9, output_pf=.8, efficiency=.9) == pytest.approx(8000/(230*.9*.9))

def test_frame_never_returns_undersized():
    with pytest.raises(ValueError):
        suggest_frame_size(1001)

def test_undersized_charger_is_only_estimate():
    result = charger_check(200, 10)
    assert not result['ok'] and result['recharge_time_h'] == 24
    assert 'estimate' in result['estimate_warning'].lower()

def test_ventilation_assumptions_not_claimed_compliant():
    assert 'NOT' in required_airflow(100, 1)['standard']
    with pytest.raises(NotImplementedError):
        estimate_float_current(100)
    with pytest.raises(ValueError):
        required_airflow(-1, 1)

def test_redundancy_does_not_invent_overload_window():
    assert modules_needed(500, 250, '2N')['within_overload_window'] is None
    with pytest.raises(ValueError):
        modules_needed(500, 0, '2N')

from phylax.core.battery import ieee485_required_ah, string_configuration
from phylax.core.transfer import check_dual_bus

def test_energy_estimate_requires_explicit_temperature_factor():
    args = dict(load_w=1000, autonomy_hours=2, string_voltage=240, chemistry='VRLA/AGM')
    with pytest.raises(ValueError, match='temperature factor'):
        ieee485_required_ah(**args)
    warm = ieee485_required_ah(**args, temperature_factor=1)
    cold = ieee485_required_ah(**args, temperature_factor=1.4)
    assert cold['required_ah'] == pytest.approx(1.4 * warm['required_ah'])
    assert 'not' in cold['warning'].lower() or 'does not' in cold['warning'].lower()

def test_energy_estimate_rejects_unknown_chemistry_and_invalid_inputs():
    args = dict(load_w=1000, autonomy_hours=2, string_voltage=240, chemistry='VRLA/AGM', temperature_factor=1)
    with pytest.raises(ValueError, match='chemistry'):
        ieee485_required_ah(**(args | {'chemistry': 'unknown'}))
    with pytest.raises(ValueError):
        ieee485_required_ah(**(args | {'inverter_efficiency': 1.2}))
    with pytest.raises(ValueError):
        string_configuration(100, 0, 12, 240)

def test_dual_bus_transfer_evidence_and_imbalance():
    args = dict(load_kva=500, modules_per_bus=2, module_kva=250, normal_a_fraction=.6)
    unknown = check_dual_bus(**args, can_transfer_all_load=None, transfer_verified=False)
    assert unknown['normal_a_pct'] == pytest.approx(60)
    assert unknown['normal_b_pct'] == pytest.approx(40)
    assert unknown['bus_loss_survives_screening'] is None
    confirmed = check_dual_bus(**args, can_transfer_all_load=True, transfer_verified=True)
    assert confirmed['bus_loss_survives_screening'] is True
    assert confirmed['a_single_module_failure_pct_no_transfer'] == pytest.approx(120)
    assert check_dual_bus(**args, can_transfer_all_load=False, transfer_verified=True)['bus_loss_survives_screening'] is False

def test_single_module_on_bus_fails_without_redistribution():
    result = check_dual_bus(load_kva=100, modules_per_bus=1, module_kva=100, normal_a_fraction=.5,
                            can_transfer_all_load=True, transfer_verified=False)
    assert result['a_single_module_failure_pct_no_transfer'] is None
    assert result['bus_loss_survives_screening'] is None

from phylax.core.referenced_catalog import load_referenced_catalog, size_from_extract

def test_referenced_catalog_cross_brand_and_temperature():
    rows = load_referenced_catalog()
    assert {r.brand for r in rows} == {'CSB', 'GS Yuasa', 'EnerSys', 'Panasonic'}
    csb = next(r for r in rows if r.model == 'HR1234W')
    kwargs = {k: v for k, v in ARGS.items() if k not in ('cells_per_block', 'manufacturer_table')}
    result = size_from_extract(csb, table_temperature_c=25, **kwargs)
    assert result['parallel_strings'] == 4
    assert result['source_revision'] == 'RA260131'
    with pytest.raises(ValueError, match='temperature'):
        size_from_extract(csb, table_temperature_c=20, **kwargs)
    panasonic = next(r for r in rows if r.brand == 'Panasonic')
    with pytest.raises(ValueError, match='No constant-power'):
        size_from_extract(panasonic, table_temperature_c=25, **kwargs)

def test_extract_converts_enersys_per_cell_to_per_block():
    enersys = next(r for r in load_referenced_catalog() if r.brand == 'EnerSys')
    assert enersys.cells_per_block == 6
    assert enersys.constant_power_rows[0].watts_per_block == 6000
