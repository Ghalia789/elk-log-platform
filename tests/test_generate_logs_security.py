import pytest

from scripts.generate_logs import safe_output_path


def test_generator_rejects_output_path_outside_allowed_roots():
	with pytest.raises(ValueError, match="inside the project directory or system temp directory"):
		safe_output_path("/etc/passwd")
