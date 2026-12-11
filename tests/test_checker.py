"""Unit tests for the GBIF species taxonomy checker."""

import json
import tempfile
from pathlib import Path
from unittest import mock

import pytest

from checker.main import (
    extract_genus,
    gbif_lookup,
    generate_report,
    load_config,
    query_gbif_species,
    read_input_species,
    resolve_base_dirs,
    resolve_input_files,
    resolve_output_path,
    search_gbif_genus,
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


class TestSearchGbifGenus:
    """Test GBIF genus search with mocked HTTP requests."""

    @mock.patch('checker.main.requests.get')
    def test_search_gbif_genus_success(self, mock_get):
        """Test successful genus search."""
        mock_response = mock.Mock()
        mock_response.json.return_value = {
            "results": [
                {
                    "key": 1234,
                    "rank": "GENUS",
                    "kingdom": "Animalia",
                    "scientificName": "Ancyloscelis",
                    "canonicalName": "Ancyloscelis"
                }
            ]
        }
        mock_get.return_value = mock_response

        result = search_gbif_genus("Ancyloscelis")

        assert result is not None
        assert result["valid_species_name"] == "Ancyloscelis"
        assert result["ID"] == 1234
        assert result["match_level"] == "genus"

    @mock.patch('checker.main.requests.get')
    def test_search_gbif_genus_no_results(self, mock_get):
        """Test genus search with no results."""
        mock_response = mock.Mock()
        mock_response.json.return_value = {"results": []}
        mock_get.return_value = mock_response

        result = search_gbif_genus("NonexistentGenus")

        assert result is None

    @mock.patch('checker.main.requests.get')
    def test_search_gbif_genus_filtered_by_kingdom(self, mock_get):
        """Test that genus search filters by kingdom."""
        mock_response = mock.Mock()
        mock_response.json.return_value = {
            "results": [
                {
                    "key": 999,
                    "rank": "GENUS",
                    "kingdom": "Plantae",
                    "scientificName": "SomePlant"
                },
                {
                    "key": 1234,
                    "rank": "GENUS",
                    "kingdom": "Animalia",
                    "scientificName": "Ancyloscelis"
                }
            ]
        }
        mock_get.return_value = mock_response

        result = search_gbif_genus("Test", kingdom_filter="Animalia")

        assert result is not None
        assert result["ID"] == 1234
        assert result["valid_species_name"] == "Ancyloscelis"

    @mock.patch('checker.main.requests.get')
    def test_search_gbif_genus_wrong_rank(self, mock_get):
        """Test that only GENUS rank results are returned."""
        mock_response = mock.Mock()
        mock_response.json.return_value = {
            "results": [
                {
                    "key": 999,
                    "rank": "SPECIES",
                    "kingdom": "Animalia",
                    "scientificName": "Ancyloscelis apiformis"
                }
            ]
        }
        mock_get.return_value = mock_response

        result = search_gbif_genus("Test")

        assert result is None

    @mock.patch('checker.main.requests.get')
    def test_search_gbif_genus_exception_handling(self, mock_get):
        """Test exception handling in genus search."""
        mock_get.side_effect = Exception("Network error")

        result = search_gbif_genus("Test")

        assert result is None


class TestGbifLookup:
    """Test GBIF lookup with mocked HTTP requests."""

    @mock.patch('checker.main.requests.get')
    def test_gbif_lookup_exact_match(self, mock_get):
        """Test GBIF lookup with exact match."""
        mock_response = mock.Mock()
        mock_response.json.return_value = {
            "usageKey": 5678,
            "scientificName": "Ancyloscelis apiformis",
            "canonicalName": "Ancyloscelis apiformis",
            "matchType": "EXACT",
            "confidence": 100,
            "rank": "SPECIES"
        }
        mock_get.return_value = mock_response

        result = gbif_lookup("Ancyloscelis apiformis")

        assert result is not None
        assert result["valid_species_name"] == "Ancyloscelis apiformis"
        assert result["ID"] == 5678
        assert result["match_level"] == "species"

    @mock.patch('checker.main.requests.get')
    def test_gbif_lookup_genus_rank(self, mock_get):
        """Test GBIF lookup for genus."""
        mock_response = mock.Mock()
        mock_response.json.return_value = {
            "usageKey": 1234,
            "scientificName": "Ancyloscelis",
            "canonicalName": "Ancyloscelis",
            "matchType": "EXACT",
            "confidence": 100,
            "rank": "GENUS"
        }
        mock_get.return_value = mock_response

        result = gbif_lookup("Ancyloscelis")

        assert result is not None
        assert result["match_level"] == "genus"

    @mock.patch('checker.main.requests.get')
    @mock.patch('checker.main.search_gbif_genus')
    def test_gbif_lookup_no_match_fallback_to_genus_search(self, mock_search, mock_get):
        """Test fallback to genus search when no exact match."""
        # First call (gbif_lookup) returns no match
        mock_get.return_value.json.return_value = {"matchType": "NONE"}
        # Second call (search_gbif_genus) returns a result
        mock_search.return_value = {
            "valid_species_name": "Ancyloscelis",
            "ID": 1234,
            "match_level": "genus"
        }

        result = gbif_lookup("Ancyloscelis sp.")

        assert result is not None
        assert result["match_level"] == "genus"
        mock_search.assert_called_once()

    @mock.patch('checker.main.requests.get')
    def test_gbif_lookup_no_match_no_genus_extraction(self, mock_get):
        """Test when no match and genus cannot be extracted."""
        mock_get.return_value.json.return_value = {"matchType": "NONE"}

        result = gbif_lookup("123invalid")

        assert result is None


class TestQueryGbifSpecies:
    """Test query orchestration with mocked GBIF API."""

    @mock.patch('checker.main.gbif_lookup')
    def test_query_gbif_species_full_name_match(self, mock_lookup):
        """Test successful species query with full name match."""
        mock_lookup.return_value = {
            "valid_species_name": "Ancyloscelis apiformis",
            "ID": 5678,
            "match_level": "species"
        }

        result = query_gbif_species("Ancyloscelis apiformis")

        assert result["input_species_name"] == "Ancyloscelis apiformis"
        assert result["valid_species_name"] == "Ancyloscelis apiformis"
        assert result["ID"] == 5678

    @mock.patch('checker.main.gbif_lookup')
    def test_query_gbif_species_fallback_to_genus(self, mock_lookup):
        """Test fallback to genus search when full name has no match."""
        # First call returns None, second call returns genus match
        mock_lookup.side_effect = [
            None,  # Full name lookup fails
            {  # Genus lookup succeeds
                "valid_species_name": "Ancyloscelis",
                "ID": 1234,
                "match_level": "genus"
            }
        ]

        result = query_gbif_species("Ancyloscelis sp.")

        assert result["input_species_name"] == "Ancyloscelis sp."
        assert result["match_level"] == "genus"
        assert result["ID"] == 1234

    @mock.patch('checker.main.gbif_lookup')
    def test_query_gbif_species_no_match(self, mock_lookup):
        """Test when species cannot be matched."""
        mock_lookup.return_value = None

        result = query_gbif_species("NonexistentSpecies1234")

        assert result["input_species_name"] == "NonexistentSpecies1234"
        assert result["valid_species_name"] is None
        assert result["ID"] is None
        assert result["match_level"] is None

    @mock.patch('checker.main.gbif_lookup')
    def test_query_gbif_species_exception_handling(self, mock_lookup):
        """Test exception handling in species query."""
        mock_lookup.side_effect = Exception("API error")

        result = query_gbif_species("TestSpecies")

        assert result["input_species_name"] == "TestSpecies"
        assert result["valid_species_name"] is None
        assert result["ID"] is None
        assert "error" in result


class TestGenerateReport:
    """Test report generation with mocked GBIF API."""

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_report_success(self, mock_query):
        """Test successful report generation."""
        mock_query.side_effect = [
            {
                "input_species_name": "Ancyloscelis apiformis",
                "valid_species_name": "Ancyloscelis apiformis",
                "ID": 5678,
                "match_level": "species"
            },
            {
                "input_species_name": "Bombus terrestris",
                "valid_species_name": "Bombus terrestris",
                "ID": 1111,
                "match_level": "species"
            }
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create input file
            input_file = Path(tmpdir) / "species.txt"
            input_file.write_text("Ancyloscelis apiformis\nBombus terrestris\n")

            # Create output file
            output_file = Path(tmpdir) / "report.json"

            # Generate report
            generate_report(str(input_file), str(output_file))

            # Verify output
            assert output_file.exists()
            with open(output_file) as f:
                report = json.load(f)

            assert len(report) == 2
            assert report[0]["input_species_name"] == "Ancyloscelis apiformis"
            assert report[1]["input_species_name"] == "Bombus terrestris"

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_report_with_unmatched_species(self, mock_query):
        """Test report generation with some unmatched species."""
        mock_query.side_effect = [
            {
                "input_species_name": "Ancyloscelis apiformis",
                "valid_species_name": "Ancyloscelis apiformis",
                "ID": 5678,
                "match_level": "species"
            },
            {
                "input_species_name": "FakeSpecies",
                "valid_species_name": None,
                "ID": None,
                "match_level": None
            }
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            input_file = Path(tmpdir) / "species.txt"
            input_file.write_text("Ancyloscelis apiformis\nFakeSpecies\n")

            output_file = Path(tmpdir) / "report.json"
            generate_report(str(input_file), str(output_file))

            with open(output_file) as f:
                report = json.load(f)

            assert len(report) == 2
            assert report[0]["ID"] == 5678
            assert report[1]["ID"] is None

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_report_empty_file(self, mock_query):
        """Test report generation with empty input file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            input_file = Path(tmpdir) / "species.txt"
            input_file.write_text("")  # Empty file

            output_file = Path(tmpdir) / "report.json"
            generate_report(str(input_file), str(output_file))

            with open(output_file) as f:
                report = json.load(f)

            assert report == []
            mock_query.assert_not_called()

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_report_file_format(self, mock_query):
        """Test that report JSON is properly formatted."""
        mock_query.return_value = {
            "input_species_name": "Test Species",
            "valid_species_name": "Test Species",
            "ID": 1234,
            "match_level": "species"
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            input_file = Path(tmpdir) / "species.txt"
            input_file.write_text("Test Species\n")

            output_file = Path(tmpdir) / "report.json"
            generate_report(str(input_file), str(output_file))

            # Verify JSON is valid and has required fields
            with open(output_file) as f:
                report = json.load(f)

            assert len(report) == 1
            entry = report[0]
            assert "input_species_name" in entry
            assert "valid_species_name" in entry
            assert "ID" in entry
            assert "match_level" in entry


class TestGenerateReports:
    """Test batch report generation with multiple files."""

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_reports_single_file(self, mock_query):
        """Test generate_reports with a single file."""
        mock_query.return_value = {
            "input_species_name": "Ancyloscelis apiformis",
            "valid_species_name": "Ancyloscelis apiformis",
            "ID": 5678,
            "match_level": "species"
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create config
            config_data = {
                "input": {"data_dir": str(Path(tmpdir) / "data")},
                "output": {"base_dir": str(Path(tmpdir) / "outputs")}
            }
            config_file = Path(tmpdir) / "config.yaml"
            import yaml
            with open(config_file, 'w') as f:
                yaml.dump(config_data, f)

            # Create input file
            data_dir = Path(tmpdir) / "data"
            data_dir.mkdir()
            input_file = data_dir / "species.txt"
            input_file.write_text("Ancyloscelis apiformis\n")

            # Generate reports
            from checker.main import generate_reports
            generate_reports(str(config_file), input_file="species.txt")

            # Verify output
            output_file = Path(tmpdir) / "outputs" / "species_output_report.json"
            assert output_file.exists()
            with open(output_file) as f:
                report = json.load(f)
            assert len(report) == 1

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_reports_with_output_file(self, mock_query):
        """Test generate_reports with custom output file."""
        mock_query.return_value = {
            "input_species_name": "Test",
            "valid_species_name": "Test",
            "ID": 1234,
            "match_level": "species"
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            config_data = {
                "input": {"data_dir": str(Path(tmpdir) / "data")},
                "output": {"base_dir": str(Path(tmpdir) / "outputs")}
            }
            config_file = Path(tmpdir) / "config.yaml"
            import yaml
            with open(config_file, 'w') as f:
                yaml.dump(config_data, f)

            data_dir = Path(tmpdir) / "data"
            data_dir.mkdir()
            input_file = data_dir / "species.txt"
            input_file.write_text("Test\n")

            from checker.main import generate_reports
            generate_reports(
                str(config_file),
                input_file="species.txt",
                output_file="custom_report.json"
            )

            output_file = Path(tmpdir) / "outputs" / "custom_report.json"
            assert output_file.exists()

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_reports_multiple_files(self, mock_query):
        """Test generate_reports processing multiple files."""
        mock_query.return_value = {
            "input_species_name": "Species",
            "valid_species_name": "Species",
            "ID": 1234,
            "match_level": "species"
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            config_data = {
                "input": {"data_dir": str(Path(tmpdir) / "data")},
                "output": {"base_dir": str(Path(tmpdir) / "outputs")}
            }
            config_file = Path(tmpdir) / "config.yaml"
            import yaml
            with open(config_file, 'w') as f:
                yaml.dump(config_data, f)

            # Create multiple input files
            data_dir = Path(tmpdir) / "data"
            data_dir.mkdir()
            (data_dir / "file1.txt").write_text("Species1\n")
            (data_dir / "file2.txt").write_text("Species2\n")

            from checker.main import generate_reports
            generate_reports(str(config_file))

            # Verify both outputs exist
            outputs_dir = Path(tmpdir) / "outputs"
            assert (outputs_dir / "file1_output_report.json").exists()
            assert (outputs_dir / "file2_output_report.json").exists()

    @mock.patch('checker.main.query_gbif_species')
    def test_generate_reports_error_multiple_files_with_output_file(self, mock_query):
        """Test that error is raised when using output_file with multiple inputs."""
        with tempfile.TemporaryDirectory() as tmpdir:
            config_data = {
                "input": {"data_dir": str(Path(tmpdir) / "data")},
                "output": {"base_dir": str(Path(tmpdir) / "outputs")}
            }
            config_file = Path(tmpdir) / "config.yaml"
            import yaml
            with open(config_file, 'w') as f:
                yaml.dump(config_data, f)

            # Create multiple input files
            data_dir = Path(tmpdir) / "data"
            data_dir.mkdir()
            (data_dir / "file1.txt").write_text("Species1\n")
            (data_dir / "file2.txt").write_text("Species2\n")

            from checker.main import generate_reports
            # Should raise error because output_file can't be used with multiple inputs
            with pytest.raises(ValueError):
                generate_reports(
                    str(config_file),
                    output_file="custom.json"
                )


class TestCLI:
    """Test command-line interface."""

    @mock.patch('checker.main.generate_reports')
    def test_main_default_config(self, mock_generate):
        """Test CLI with default config path."""
        from checker.__main__ import main
        
        with mock.patch('sys.argv', ['checker']):
            main()
            
            # Verify generate_reports was called with defaults
            mock_generate.assert_called_once()
            call_kwargs = mock_generate.call_args[1]
            assert call_kwargs['config_path'] == 'configs/config.yaml'
            assert call_kwargs['input_file'] is None
            assert call_kwargs['output_file'] is None

    @mock.patch('checker.__main__.generate_reports')
    def test_main_with_config_arg(self, mock_generate):
        """Test CLI with custom config."""
        from checker.__main__ import main
        
        with mock.patch('sys.argv', ['checker', '--config', 'custom.yaml']):
            main()
            
            call_kwargs = mock_generate.call_args[1]
            assert call_kwargs['config_path'] == 'custom.yaml'

    @mock.patch('checker.__main__.generate_reports')
    def test_main_with_input_file_arg(self, mock_generate):
        """Test CLI with input file argument."""
        from checker.__main__ import main
        
        with mock.patch('sys.argv', ['checker', '--input-file', 'data/species.txt']):
            main()
            
            call_kwargs = mock_generate.call_args[1]
            assert call_kwargs['input_file'] == 'data/species.txt'

    @mock.patch('checker.__main__.generate_reports')
    def test_main_with_output_file_arg(self, mock_generate):
        """Test CLI with output file argument."""
        from checker.__main__ import main
        
        with mock.patch('sys.argv', ['checker', '--output-file', 'results/report.json']):
            main()
            
            call_kwargs = mock_generate.call_args[1]
            assert call_kwargs['output_file'] == 'results/report.json'

    @mock.patch('checker.__main__.generate_reports')
    def test_main_with_all_args(self, mock_generate):
        """Test CLI with all arguments."""
        from checker.__main__ import main
        
        with mock.patch('sys.argv', [
            'checker',
            '--config', 'config/custom.yaml',
            '--input-file', 'data/species.txt',
            '--output-file', 'results/report.json'
        ]):
            main()
            
            call_kwargs = mock_generate.call_args[1]
            assert call_kwargs['config_path'] == 'config/custom.yaml'
            assert call_kwargs['input_file'] == 'data/species.txt'
            assert call_kwargs['output_file'] == 'results/report.json'

    @mock.patch('checker.__main__.exit')
    @mock.patch('checker.__main__.generate_reports')
    def test_main_error_handling(self, mock_generate, mock_exit):
        """Test CLI error handling."""
        from checker.__main__ import main
        
        # Make generate_reports raise an exception
        mock_generate.side_effect = FileNotFoundError("Config file not found")
        
        with mock.patch('sys.argv', ['checker']):
            main()
            
            # Verify exit was called with code 1
            mock_exit.assert_called_once_with(1)

    @mock.patch('checker.__main__.exit')
    @mock.patch('checker.__main__.generate_reports')
    @mock.patch('builtins.print')
    def test_main_error_message_printed(self, mock_print, mock_generate, mock_exit):
        """Test that error message is printed on exception."""
        from checker.__main__ import main
        
        error_msg = "Test error message"
        mock_generate.side_effect = RuntimeError(error_msg)
        
        with mock.patch('sys.argv', ['checker']):
            main()
            
            # Verify error message was printed
            mock_print.assert_called()
            printed_messages = [str(call[0][0]) for call in mock_print.call_args_list]
            assert any("FATAL ERROR" in msg for msg in printed_messages)
            # Verify exit was called with code 1
            mock_exit.assert_called_once_with(1)
