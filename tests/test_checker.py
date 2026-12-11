"""Unit tests for the GBIF species taxonomy checker."""

import json
import tempfile
from pathlib import Path
from unittest import mock

import pytest

from checker.main import (
    extract_genus,
    load_config,
    read_input_species,
    resolve_base_dirs,
    resolve_input_files,
    resolve_output_path,
)


class TestExtractGenus:
    """Test genus extraction from species names."""

    def test_extract_genus_simple_binomial(self):
        """Test extraction from simple binomial species name."""
        assert extract_genus("Ancyloscelis apiformis") == "Ancyloscelis"

    def test_extract_genus_with_underscore(self):
        """Test extraction with underscores instead of spaces."""
        assert extract_genus("Ancyloscelis_apiformis") == "Ancyloscelis"

    def test_extract_genus_with_sp_marker(self):
        """Test extraction with 'sp.' morphospecies marker."""
        assert extract_genus("Ancyloscelis sp.") == "Ancyloscelis"
        assert extract_genus("Ancyloscelis sp") == "Ancyloscelis"

    def test_extract_genus_with_cf_marker(self):
        """Test extraction with 'cf.' (confer) marker."""
        assert extract_genus("Ancyloscelis cf. apiformis") == "Ancyloscelis"

    def test_extract_genus_with_aff_marker(self):
        """Test extraction with 'aff.' (affinis) marker."""
        assert extract_genus("Ancyloscelis aff. apiformis") == "Ancyloscelis"

    def test_extract_genus_with_numbered_sp_marker(self):
        """Test extraction with numbered morphospecies marker."""
        assert extract_genus("Ancyloscelis sp.1") == "Ancyloscelis"
        assert extract_genus("Ancyloscelis sp2") == "Ancyloscelis"

    def test_extract_genus_invalid_input(self):
        """Test extraction from invalid input."""
        assert extract_genus("123invalid") is None
        assert extract_genus("") is None
        assert extract_genus("   ") is None

    def test_extract_genus_lowercase_genus(self):
        """Test that genus must start with capital letter."""
        assert extract_genus("lowercase species name") is None

    def test_extract_genus_hyphenated_genus(self):
        """Test extraction with hyphenated genus names."""
        assert extract_genus("Multi-genus apiformis") == "Multi-genus"


class TestReadInputSpecies:
    """Test reading species from input files."""

    def test_read_input_species_basic(self):
        """Test reading basic species list."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write("Ancyloscelis apiformis\n")
            f.write("Bombus terrestris\n")
            f.write("Apis mellifera\n")
            temp_path = f.name

        try:
            species = read_input_species(temp_path)
            assert len(species) == 3
            assert species[0] == "Ancyloscelis apiformis"
            assert species[1] == "Bombus terrestris"
            assert species[2] == "Apis mellifera"
        finally:
            Path(temp_path).unlink()

    def test_read_input_species_empty_lines(self):
        """Test that empty lines are skipped."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write("Species1\n")
            f.write("\n")
            f.write("  \n")
            f.write("Species2\n")
            temp_path = f.name

        try:
            species = read_input_species(temp_path)
            assert len(species) == 2
            assert species[0] == "Species1"
            assert species[1] == "Species2"
        finally:
            Path(temp_path).unlink()

    def test_read_input_species_whitespace_trimming(self):
        """Test that leading/trailing whitespace is trimmed."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write("  Species1  \n")
            f.write("\tSpecies2\t\n")
            temp_path = f.name

        try:
            species = read_input_species(temp_path)
            assert species[0] == "Species1"
            assert species[1] == "Species2"
        finally:
            Path(temp_path).unlink()

    def test_read_input_species_nonexistent_file(self):
        """Test that FileNotFoundError is raised for missing file."""
        with pytest.raises(FileNotFoundError):
            read_input_species("/nonexistent/path/file.txt")


class TestLoadConfig:
    """Test configuration file loading."""

    def test_load_config_missing_file(self):
        """Test that FileNotFoundError is raised for missing config."""
        with pytest.raises(FileNotFoundError):
            load_config("/nonexistent/config.yaml")

    def test_load_config_valid_file(self):
        """Test loading valid configuration."""
        config_data = {
            "input": {"data_dir": "data"},
            "output": {"base_dir": "outputs"}
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            json.dump(config_data, f)  # Using JSON for temp storage
            temp_path = f.name

        try:
            # Create proper YAML file
            import yaml
            with open(temp_path, 'w', encoding='utf-8') as f:
                yaml.dump(config_data, f)

            input_dir, output_dir = load_config(temp_path)
            assert input_dir == Path("data")
            assert output_dir == Path("outputs")
        finally:
            Path(temp_path).unlink()

    def test_load_config_empty_file(self):
        """Test loading empty YAML file."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            f.write("")
            temp_path = f.name

        try:
            input_dir, output_dir = load_config(temp_path)
            # Should use defaults
            assert input_dir == Path("data")
            assert output_dir == Path("outputs")
        finally:
            Path(temp_path).unlink()

    def test_load_config_missing_keys(self):
        """Test loading config with missing keys."""
        config_data = {"input": {}}

        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            import yaml
            yaml.dump(config_data, f)
            temp_path = f.name

        try:
            input_dir, output_dir = load_config(temp_path)
            # Should use defaults for missing keys
            assert input_dir == Path("data")
            assert output_dir == Path("outputs")
        finally:
            Path(temp_path).unlink()


class TestResolveOutputPath:
    """Test output path resolution."""

    def test_resolve_output_path_default(self):
        """Test default output path generation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            input_dir = Path(tmpdir) / "data"
            output_dir = Path(tmpdir) / "outputs"
            input_dir.mkdir()
            output_dir.mkdir()
            
            input_path = input_dir / "subdir" / "species.txt"
            
            result = resolve_output_path(output_dir, input_dir, input_path)
            expected = output_dir / "subdir" / "species_output_report.json"
            assert result == expected

    def test_resolve_output_path_root_input(self):
        """Test output path for root-level input file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            input_dir = Path(tmpdir) / "data"
            output_dir = Path(tmpdir) / "outputs"
            input_dir.mkdir()
            output_dir.mkdir()
            
            input_path = input_dir / "species.txt"
            
            result = resolve_output_path(output_dir, input_dir, input_path)
            expected = output_dir / "species_output_report.json"
            assert result == expected

    def test_resolve_output_path_custom_output(self):
        """Test custom output file path."""
        with tempfile.TemporaryDirectory() as tmpdir:
            input_dir = Path(tmpdir) / "data"
            output_dir = Path(tmpdir) / "outputs"
            input_dir.mkdir()
            output_dir.mkdir()
            
            input_path = input_dir / "species.txt"
            
            result = resolve_output_path(output_dir, input_dir, input_path, "custom_report.json")
            expected = output_dir / "custom_report.json"
            assert result == expected

    def test_resolve_output_path_absolute_custom(self):
        """Test that absolute custom paths are used as-is."""
        with tempfile.TemporaryDirectory() as tmpdir:
            input_dir = Path(tmpdir) / "data"
            output_dir = Path(tmpdir) / "outputs"
            input_dir.mkdir()
            output_dir.mkdir()
            
            input_path = input_dir / "species.txt"
            
            result = resolve_output_path(output_dir, input_dir, input_path, str(Path(tmpdir) / "report.json"))
            expected = Path(tmpdir) / "report.json"
            assert result == expected


class TestResolveInputFiles:
    """Test input file resolution."""

    def test_resolve_input_files_no_files_found(self):
        """Test that FileNotFoundError is raised when no .txt files found."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_data = {
                "input": {"data_dir": tmpdir},
                "output": {"base_dir": tmpdir}
            }

            with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
                import yaml
                yaml.dump(config_data, f)
                config_path = f.name

            try:
                with pytest.raises(FileNotFoundError):
                    resolve_input_files(config_path)
            finally:
                Path(config_path).unlink()

    def test_resolve_input_files_specific_file(self):
        """Test resolving a specific input file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a test file
            test_file = Path(tmpdir) / "test.txt"
            test_file.write_text("Species1\n")

            config_data = {
                "input": {"data_dir": tmpdir},
                "output": {"base_dir": tmpdir}
            }

            with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
                import yaml
                yaml.dump(config_data, f)
                config_path = f.name

            try:
                input_dir, output_dir, input_files = resolve_input_files(config_path, "test.txt")
                assert len(input_files) == 1
                assert input_files[0].name == "test.txt"
            finally:
                Path(config_path).unlink()


class TestResolveBaseDirs:
    """Test base directory resolution."""

    def test_resolve_base_dirs_creates_directories(self):
        """Test that directories are created if they don't exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir) / "data"
            output_dir = Path(tmpdir) / "outputs"

            config_data = {
                "input": {"data_dir": str(data_dir)},
                "output": {"base_dir": str(output_dir)}
            }

            with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
                import yaml
                yaml.dump(config_data, f)
                config_path = f.name

            try:
                input_dir, output_dir_result = resolve_base_dirs(config_path)
                assert input_dir.exists()
                assert output_dir_result.exists()
            finally:
                Path(config_path).unlink()

    def test_resolve_base_dirs_already_exist(self):
        """Test that existing directories are not removed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = Path(tmpdir) / "data"
            output_dir = Path(tmpdir) / "outputs"
            data_dir.mkdir(parents=True)
            output_dir.mkdir(parents=True)

            # Create a test file to ensure directory is preserved
            test_file = data_dir / "test.txt"
            test_file.write_text("test")

            config_data = {
                "input": {"data_dir": str(data_dir)},
                "output": {"base_dir": str(output_dir)}
            }

            with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
                import yaml
                yaml.dump(config_data, f)
                config_path = f.name

            try:
                input_dir, output_dir_result = resolve_base_dirs(config_path)
                assert test_file.exists()
            finally:
                Path(config_path).unlink()


class TestIntegration:
    """Integration tests for the checker workflow."""

    def test_end_to_end_file_reading(self):
        """Test end-to-end file reading and processing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create test data directory
            data_dir = Path(tmpdir) / "data"
            data_dir.mkdir()
            
            # Create test species file
            test_file = data_dir / "species.txt"
            test_file.write_text("Ancyloscelis apiformis\nBombus terrestris\n")

            # Create config
            config_data = {
                "input": {"data_dir": str(data_dir)},
                "output": {"base_dir": str(Path(tmpdir) / "outputs")}
            }

            with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
                import yaml
                yaml.dump(config_data, f)
                config_path = f.name

            try:
                input_dir, output_dir, input_files = resolve_input_files(config_path, "species.txt")
                species = read_input_species(input_files[0])
                
                assert len(species) == 2
                assert all(extract_genus(s) is not None for s in species)
            finally:
                Path(config_path).unlink()
