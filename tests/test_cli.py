"""Smoke tests for the CLI wiring — the --amount path needs no key or PDF."""
import json

import cli


def test_amount_path_runs_and_splits(capsys):
    rc = cli.main(["--amount", "247.86", "--config", "config/tenants.example.yaml"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Total: $247.86" in out
    assert "$    99.14" in out  # Tenant One @ 40%


def test_amount_path_can_print_json(capsys):
    rc = cli.main([
        "--amount",
        "247.86",
        "--config",
        "config/tenants.example.yaml",
        "--json",
    ])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["config_path"] == "config/tenants.example.yaml"
    assert payload["method"] == "fixed_percent"
    assert payload["total"] == "247.86"
    assert payload["charges"][0]["amount"] == "99.14"


def test_amount_path_can_print_csv(capsys):
    rc = cli.main([
        "--amount",
        "247.86",
        "--config",
        "config/tenants.example.yaml",
        "--csv",
    ])
    out = capsys.readouterr().out
    assert rc == 0
    assert out.splitlines() == [
        "unit,tenant,weight,amount",
        "A,Tenant One,40,99.14",
        "B,Tenant Two,35,86.75",
        "C,Tenant Three,25,61.97",
    ]


def test_rejects_multiple_output_formats(capsys):
    try:
        cli.main(["--amount", "10.00", "--json", "--csv"])
    except SystemExit as e:
        assert e.code == 2
    else:
        raise AssertionError("expected SystemExit")


def test_requires_pdf_or_amount(capsys):
    # argparse calls parser.error -> SystemExit(2)
    try:
        cli.main([])
    except SystemExit as e:
        assert e.code == 2
    else:
        raise AssertionError("expected SystemExit")


def test_missing_config_returns_2(capsys):
    rc = cli.main(["--amount", "10.00", "--config", "config/does_not_exist.yaml"])
    assert rc == 2


def test_invalid_config_yaml_returns_2(tmp_path, capsys):
    config = tmp_path / "tenants.yaml"
    config.write_text("method: [\n")

    rc = cli.main(["--amount", "10.00", "--config", str(config)])
    err = capsys.readouterr().err

    assert rc == 2
    assert "invalid YAML in config" in err


def test_invalid_utf8_config_returns_2(tmp_path, capsys):
    config = tmp_path / "tenants.yaml"
    config.write_bytes(b"method: equal\n# \xff\n")

    rc = cli.main(["--amount", "10.00", "--config", str(config)])
    err = capsys.readouterr().err

    assert rc == 2
    assert f"could not decode config {config} as UTF-8" in err


def test_duplicate_config_keys_return_2(tmp_path, capsys):
    config = tmp_path / "tenants.yaml"
    config.write_text("""
method: equal
units:
  - unit: A
    tenant: Tenant One
    tenant: Tenant Override
""")

    rc = cli.main(["--amount", "10.00", "--config", str(config)])
    err = capsys.readouterr().err

    assert rc == 2
    assert "invalid YAML in config" in err
    assert "found duplicate key (tenant)" in err


def test_empty_config_returns_2(tmp_path, capsys):
    config = tmp_path / "tenants.yaml"
    config.write_text("")

    rc = cli.main(["--amount", "10.00", "--config", str(config)])
    err = capsys.readouterr().err

    assert rc == 2
    assert "config must be a YAML mapping" in err


def test_config_path_expands_user_home(monkeypatch, tmp_path, capsys):
    home = tmp_path / "home"
    config_dir = home / "configs"
    config_dir.mkdir(parents=True)
    config = config_dir / "tenants.yaml"
    config.write_text("""
method: equal
units:
  - unit: A
    tenant: Tenant One
""")
    monkeypatch.setenv("HOME", str(home))

    rc = cli.main(["--amount", "10.00", "--config", "~/configs/tenants.yaml"])
    out = capsys.readouterr().out

    assert rc == 0
    assert "Total: $10.00" in out


def test_unreadable_config_path_returns_2(tmp_path, capsys):
    rc = cli.main(["--amount", "10.00", "--config", str(tmp_path)])
    err = capsys.readouterr().err

    assert rc == 2
    assert "could not read config" in err


def test_missing_pdf_returns_2(capsys):
    rc = cli.main(["does-not-exist.pdf", "--config", "config/tenants.example.yaml"])
    err = capsys.readouterr().err
    assert rc == 2
    assert "PDF not found" in err


def test_pdf_path_must_be_a_file(tmp_path, capsys):
    rc = cli.main([str(tmp_path), "--config", "config/tenants.example.yaml"])
    err = capsys.readouterr().err

    assert rc == 2
    assert "PDF path is not a file" in err


def test_pdf_path_expands_user_home(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    pdf = home / "bill.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setenv("HOME", str(home))

    def fake_parse_bill(path, model):
        from decimal import Decimal
        from parser.bill_parser import ParsedBill

        assert path == pdf
        return ParsedBill(
            amount=Decimal("10.00"),
            service_period_start=None,
            service_period_end=None,
            meter_reading=None,
        )

    monkeypatch.setattr("parser.parse_bill", fake_parse_bill)

    rc = cli.main(["~/bill.pdf", "--config", "config/tenants.example.yaml"])

    assert rc == 0


def test_invalid_amount_returns_error(capsys):
    rc = cli.main(["--amount", "not-money", "--config", "config/tenants.example.yaml"])
    err = capsys.readouterr().err
    assert rc == 1
    assert "Bill total must be a valid number" in err


def test_invalid_unit_label_returns_error(tmp_path, capsys):
    config = tmp_path / "tenants.yaml"
    config.write_text("""
method: equal
units:
  - unit: ""
    tenant: Tenant One
""")

    rc = cli.main(["--amount", "10.00", "--config", str(config)])
    err = capsys.readouterr().err

    assert rc == 1
    assert "Each config unit must have a non-empty unit" in err


def test_list_providers(capsys):
    rc = cli.main(["--list-providers"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "example" in out


def test_describe_provider_is_offline_and_lists_selector_expectations(monkeypatch, capsys):
    monkeypatch.delenv("PROVIDER1_USERNAME", raising=False)
    monkeypatch.delenv("PROVIDER1_PASSWORD", raising=False)

    rc = cli.main(["--describe-provider", "example"])
    out = capsys.readouterr().out

    assert rc == 0
    assert "Dry run only" in out
    assert 'login: label "Username" — username field' in out
    assert 'download: first link "Download PDF" — bill download' in out


def test_describe_unknown_provider_returns_2(capsys):
    rc = cli.main(["--describe-provider", "nope"])
    err = capsys.readouterr().err

    assert rc == 2
    assert "Unknown provider" in err


def test_fetch_unknown_provider_returns_2(capsys):
    rc = cli.main(["--fetch", "nope", "--config", "config/tenants.example.yaml"])
    err = capsys.readouterr().err
    assert rc == 2
    assert "Unknown provider" in err
