"""Physical-reference matching with synthetic registers, never a real PLC."""
import unittest
from drevos_gateway.verification import find_temperature, checked_mapping, reference


def sample(display, register=315):
    words = [0] * 20
    words[register - 300] = reference(display)
    return {"display": display, "words": words}


class VerificationTests(unittest.TestCase):
    def test_entered_comma_negative_and_temperature_values(self):
        self.assertEqual(reference("52,5"), 525)
        self.assertEqual(reference("-2,2"), -22)
        self.assertEqual(reference("−2,2"), -22)
        for value in (True, "nan", "1.25", "99999", "12; reboot"):
            with self.assertRaises(ValueError):
                reference(value)

    def test_a_single_or_constant_match_is_not_adopted(self):
        self.assertFalse(find_temperature([sample("52.5")])["confirmed"])
        self.assertFalse(find_temperature([sample("52.5")] * 3)["confirmed"])
        with self.assertRaises(ValueError):
            checked_mapping({"core": [sample("52.5")] * 3})

    def test_three_varied_samples_find_the_new_address(self):
        snapshots = [sample(n) for n in ("20.0", "52.5", "41.2")]
        result = find_temperature(snapshots)
        self.assertEqual(result["register"], 315)
        self.assertTrue(result["confirmed"])
        self.assertEqual(checked_mapping({"core": snapshots}), {"chamber": 311, "core": 315})

    def test_duplicate_registers_stay_ambiguous(self):
        snapshots = [sample(n) for n in ("20.0", "52.5", "41.2")]
        for snapshot in snapshots:
            snapshot["words"][16] = snapshot["words"][15]
        self.assertEqual(find_temperature(snapshots)["candidates"], [315, 316])
        with self.assertRaises(ValueError):
            checked_mapping({"core": snapshots})

    def test_no_match_wrong_word_type_and_duplicate_channel_mapping_rejected(self):
        snapshots = [sample(n, 311) for n in ("20.0", "52.5", "41.2")]
        with self.assertRaises(ValueError):
            checked_mapping({"core": snapshots})
        snapshot = sample("1.0")
        snapshot["words"][0] = True
        with self.assertRaises(ValueError):
            find_temperature([snapshot])
