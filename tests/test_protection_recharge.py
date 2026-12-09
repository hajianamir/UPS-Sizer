import pytest
from pydantic import ValidationError
from ups_sizer.core.protection import DCProtectionInputs, screen_dc_protection
from ups_sizer.core.recharge import RechargeInputs, screen_recharge

PROTECTION = dict(max_system_dc_v=500., device_dc_voltage_rating_v=600.,
                  device_continuous_rating_a=200., max_continuous_current_a=150.,
                  adjusted_conductor_ampacity_a=220., max_available_fault_a=20000.,
                  min_available_fault_a=1000., device_dc_interrupting_rating_a=25000.,
                  equipment_sccr_a=30000., documentation='Vendor ratings and site fault study')


def protect(**updates):
    return screen_dc_protection(DCProtectionInputs(**(PROTECTION | updates)))


def test_protection_never_promotes_missing_evidence():
    result = protect()
    assert result['status'] == 'incomplete'
    assert {c['name'] for c in result['checks'] if c['result'] == 'unknown'} == {
        'dc_poles_and_polarity', 'minimum_fault_clearing', 'selectivity'}


@pytest.mark.parametrize('update', [dict(device_dc_voltage_rating_v=499.),
    dict(device_continuous_rating_a=149.), dict(adjusted_conductor_ampacity_a=199.),
    dict(device_dc_interrupting_rating_a=19999.), dict(equipment_sccr_a=19999.),
    dict(device_rated_for_dc_polarity_and_poles=False)])
def test_protection_failure_wins_over_unknown(update):
    assert protect(**update)['status'] == 'fail'


def test_protection_screen_is_not_approval():
    result = protect(device_rated_for_dc_polarity_and_poles=True,
                     minimum_fault_clearing_confirmed=True, selectivity_study_confirmed=True)
    assert result['status'] == 'screened'
    assert 'not design approval' in result['warning']


def test_protection_rejects_bad_fault_data():
    with pytest.raises(ValidationError):
        protect(min_available_fault_a=20001.)
    with pytest.raises(ValidationError):
        protect(max_available_fault_a=float('nan'))
    with pytest.raises(ValidationError):
        protect(documentation='  ')

RECHARGE = dict(bank_capacity_ah=200., discharged_fraction=1., charger_max_a=10.,
                simultaneous_dc_load_a=0., battery_max_charge_a=20.,
                available_recharge_h=24., evidence='example only')


def recharge(**updates):
    return screen_recharge(RechargeInputs(**(RECHARGE | updates)))


def test_recharge_lower_bound_not_optimistic_claim():
    result = recharge()
    assert result['theoretical_minimum_h'] == 20
    assert result['status'] == 'unknown'
    assert recharge(simultaneous_dc_load_a=2.)['theoretical_minimum_h'] == 25
    assert recharge(simultaneous_dc_load_a=2.)['status'] == 'cannot_meet_under_assumptions'
    assert recharge(simultaneous_dc_load_a=10.)['theoretical_minimum_h'] is None


def test_recharge_uses_vendor_evidence_only_when_conditions_match():
    assert recharge(manufacturer_recharge_time_h=30., manufacturer_conditions_match=True)['status'] == 'manufacturer_time_exceeds_available'
    assert recharge(manufacturer_recharge_time_h=22., manufacturer_conditions_match=True)['status'] == 'manufacturer_time_within_available'
    assert recharge(manufacturer_recharge_time_h=22., manufacturer_conditions_match=False)['status'] == 'unknown'
    assert recharge(manufacturer_recharge_time_h=19., manufacturer_conditions_match=True)['status'] == 'inconsistent_evidence'


def test_recharge_bank_current_limit_and_input_validation():
    assert recharge(charger_max_a=50., battery_max_charge_a=20.)['theoretical_minimum_h'] == 10
    with pytest.raises(ValidationError):
        recharge(discharged_fraction=1.1)
    with pytest.raises(ValidationError):
        recharge(charger_max_a=-1.)
