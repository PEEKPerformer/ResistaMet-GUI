"""A source current in a file name.
"""
import pytest

from resistamet_gui.session.configure import current_label


class TestCurrentInAFileName:
    @pytest.mark.parametrize("amps, label", [
        (1e-3, '1.00mA'), (1e-4, '0.10mA'), (1e-5, '0.01mA'), (1e-6, '1.00uA'),
        (2.5e-6, '2.50uA'), (-1e-6, '-1.00uA'), (0.0, '0.00mA'), (1.0, '1000.00mA')])
    def test_label(self, amps, label):
        assert current_label(amps) == label
