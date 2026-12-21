"""合成データの決まり（docs/data-design.md）を確かめる。小さな規模で作る。"""

import hashlib

import pandas as pd
import pytest

from factory_handson import synth

CFG = synth.Config(units_per_line_day=40, units_per_chunk=16, days=2, future_days=1)
TABLES = {"inspection_header", "inspection_item", "item_master", "product_master"}
HKEY = ["unit_serial", "inspection_type", "inspection_process_code"]
IKEY = HKEY + ["item_code"]


def _digest(root):
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.csv")):
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    root = tmp_path_factory.mktemp("synth")
    m = synth.generate(root, CFG)
    return root, m


def _read(root, table, where="*"):
    files = sorted(root.glob(f"{where}/{table}/**/*.csv"))
    return pd.concat([pd.read_csv(p, dtype=str, keep_default_na=False) for p in files], ignore_index=True)


def test_four_tables_and_daily_folders(out):
    """表は4本（ヘッダー・明細・2つのマスタ）。フォルダは <表>/day=<日付>/ だけ（工場・ラインで分けない）。"""
    root, m = out
    assert set(m["rows"]) == TABLES and all(n > 0 for n in m["rows"].values())
    assert (root / "landing/inspection_header/day=2026-11-02").is_dir()
    assert (root / "future/inspection_item/day=2026-11-04").is_dir()
    assert not (root / "landing/inspection_item/day=2026-11-04").exists()
    assert list(_read(root, "inspection_item").columns) == synth.ITEM_COLS


def test_deterministic_and_idempotent(out, tmp_path):
    root, _ = out
    synth.generate(tmp_path, CFG)
    synth.generate(tmp_path, CFG)  # 2回目は作り直し（冪等）
    assert _digest(tmp_path) == _digest(root)


def test_values_do_not_depend_on_where_rows_are_made(out):
    """区切りごとに作っても（Spark のタスクに分けても）、まとめて作ったものと同じ行になる。"""
    root, _ = out
    lo, hi = 0, CFG.days
    parts = [synth.rows_for(CFG, "item", k, lo, hi) for k in reversed(synth.chunk_keys(CFG, lo, hi))]
    a = pd.concat(parts).drop(columns="day").sort_values(synth.ITEM_COLS).reset_index(drop=True)
    b = _read(root, "inspection_item", "landing").sort_values(synth.ITEM_COLS).reset_index(drop=True)
    pd.testing.assert_frame_equal(a.astype(str), b)


def test_item_rows_have_header_and_masters(out):
    root, _ = out
    head = _read(root, "inspection_header")
    item = _read(root, "inspection_item")
    master = _read(root, "item_master")
    products = _read(root, "product_master")
    keys = set(map(tuple, head[HKEY].to_numpy()))
    assert all(k in keys for k in map(tuple, item[HKEY].to_numpy()))
    line = item.unit_serial.str[1:3].radd("L")
    mk = set(zip(master.line_code, master.inspection_type, master.item_code, strict=True))
    assert all(k in mk for k in zip(line, item.inspection_type, item.item_code, strict=True))
    assert head.product_code.isin(products.product_code).all()
    assert list(products.columns) == synth.PRODUCT_COLS and products.product_code.is_unique


def _latest(df, key):
    return df.sort_values("updated_at").groupby(key, as_index=False).last()


def test_one_header_row_per_inspection_with_retest_count(out):
    """ヘッダーは1台×1検査工程で1行（版を除く）。再検査の回数は retest_count で、明細の初回 NG と合う。"""
    root, _ = out
    head = _latest(_read(root, "inspection_header"), HKEY)
    item = _latest(_read(root, "inspection_item"), IKEY)
    assert not head.duplicated(HKEY).any()
    assert list(head.columns) == synth.HEADER_COLS
    first_ng = item.groupby(HKEY).first_judge.apply(lambda s: (s == "1").any())
    final_ng = item.groupby(HKEY).retest_judge.apply(lambda s: (s == "1").any())
    h = head.set_index(HKEY)
    assert ((h.retest_count != "0") == first_ng.loc[h.index]).all()
    assert ((h.total_judge == "1") == final_ng.loc[h.index]).all()
    assert set(h.retest_count) <= {"0", "1", "2"}


def test_retest_counts_up_to_two():
    """校正のずれたテスタでは、再検査でも NG が残り、2回目の再検査と最終の NG が出る。"""
    head = synth.chunk(synth.Config(), 3, 1, 0)["header"]  # L02 の翌日分（校正のずれで NG が多い）
    e2 = (
        head[head.inspection_process_code == "E2"]
        .sort_values("updated_at")
        .drop_duplicates(HKEY, keep="last")
    )
    assert {"0", "1", "2"} == set(e2.retest_count)
    assert (e2[e2.tester_id == "E2-L02-T1"].total_judge == "1").mean() > 0.02


def test_retest_rows_reappear_next_day_with_newer_update(out):
    """再検査を入れた版が、updated_at を新しくして翌日の抽出にもう一度出る（ヘッダーも明細も）。"""
    root, _ = out
    for table, key in (("inspection_item", IKEY), ("inspection_header", HKEY)):
        df = _read(root, table)
        twice = df.groupby(key).filter(lambda x: x.updated_at.nunique() > 1)
        assert len(twice), f"{table}: 翌日の抽出に再検査の版が出ていない"
        if table == "inspection_item":
            latest = _latest(twice, key)
            first = twice.sort_values("updated_at").groupby(key, as_index=False).first()
            assert (first.retest_value == synth.NULL).all() and (latest.retest_value != synth.NULL).any()
        else:
            latest = _latest(twice, key)
            assert (latest.retest_count != "0").all()


def test_updated_at_is_never_null_and_orders_each_key(out):
    """02章の AUTO CDC は SEQUENCE BY updated_at。NULL の順序の値は扱えないので、いつも値がある。
    同じキーが2回届くときは、updated_at が違う（新しい行がはっきり決まる）。"""
    root, _ = out
    for table, key in (("inspection_item", IKEY), ("inspection_header", HKEY)):
        df = _read(root, table)
        assert not df.updated_at.isin(["", synth.NULL]).any(), table
        assert not df.duplicated(key + ["updated_at"]).any(), table


def test_quirks_null_string_and_non_numeric():
    df = synth.rows_for(synth.Config(), "item", (0, 0, 0), 0, 3)
    assert (df.retest_value == synth.NULL).mean() > 0.9
    assert df.first_value.isin(["N/A", "---", "該当なし"]).any()


def _with_header(cfg_root):
    head = _latest(_read(cfg_root, "inspection_header"), HKEY)
    item = _latest(_read(cfg_root, "inspection_item"), IKEY)
    return item.merge(head[HKEY + ["tester_id", "product_code"]], on=HKEY)


@pytest.fixture(scope="module")
def full(tmp_path_factory):
    root = tmp_path_factory.mktemp("full")
    synth.generate(root, synth.Config())
    return root


def test_drift_raises_ng_rate_on_target_line(full):
    """仕込み：L02 の完成検査 E2 の出力軸トルクは、landing の最後の日の午後からずれ、翌日分で NG が増える。"""
    item = _with_header(full)
    m = item[
        (item.unit_serial.str[1:3] == "02")
        & (item.inspection_process_code == "E2")
        & (item.item_code == "E2-000")
    ]
    rate = m.assign(d=m.tested_at.str[:10]).groupby("d").first_judge.apply(lambda s: (s == "1").mean())
    assert rate["2026-11-02"] < 0.02
    assert rate["2026-11-05"] > 0.10


def test_drift_comes_from_one_tester(full):
    """仕込み：L02 の E2 で、出力軸トルクがずれるのはテスタ T1 だけ（検査機の校正のずれ）。"""
    item = _with_header(full)
    m = item[(item.inspection_process_code == "E2") & (item.item_code == "E2-000")]
    m = m[(m.unit_serial.str[1:3] == "02") & (m.tested_at.str[:10] == "2026-11-05")]
    rate = m.groupby("tester_id").first_judge.apply(lambda s: (s == "1").mean())
    assert rate["E2-L02-T1"] > 0.15 and rate["E2-L02-T2"] < 0.05


def test_out_model_is_found_through_product_master(full):
    """仕込み：出荷検査の外観の NG は、品目マスタから引いた機種 DU-120S に偏る。"""
    item = _with_header(full).merge(_read(full, "product_master"), on="product_code")
    m = item[(item.inspection_type == "out") & (item.item_code == "F1-000")]
    rate = m.groupby("model").first_judge.apply(lambda s: (s == "1").mean())
    assert rate[synth.OUT_MODEL] > 0.03
    assert rate.drop(synth.OUT_MODEL).max() < 0.01


def test_lot_is_in_the_header():
    """仕込み：ベアリングのロットは、ヘッダーの列からたどれる。"""
    df = synth.rows_for(synth.Config(), "header", (2, 2, 0), 0, 3)
    assert (df.bearing_lot == synth.LOT["lot"]).mean() > 0.3


def test_parquet_has_the_same_rows(out, tmp_path):
    root, _ = out
    synth.generate(tmp_path, CFG, fmt="parquet")
    p = pd.concat(
        [pd.read_parquet(f) for f in sorted(tmp_path.glob("landing/inspection_header/**/*.parquet"))]
    )
    assert len(p) == len(_read(root, "inspection_header", "landing"))


def test_parquet_columns_have_types(tmp_path):
    """Parquet は型を付けて書く（02章の read_files の schemaHints は Parquet の文字列の列を変換しないため）。
    NULL は本当の NULL、測定値は数値（数値でない値は NULL）、日時は日時になる。"""
    synth.generate(tmp_path, CFG, fmt="parquet")
    item = pd.concat(
        [pd.read_parquet(f) for f in sorted(tmp_path.glob("landing/inspection_item/**/*.parquet"))]
    )
    head = pd.concat(
        [pd.read_parquet(f) for f in sorted(tmp_path.glob("landing/inspection_header/**/*.parquet"))]
    )
    master = pd.read_parquet(next(tmp_path.glob("landing/item_master/*.parquet")))
    assert str(item.tested_at.dtype).startswith("datetime64") and str(item.updated_at.dtype).startswith(
        "datetime64"
    )
    assert item.first_value.dtype == "float64" and item.retest_value.dtype == "float64"
    assert str(item.first_judge.dtype) == "Int64" and item.retest_judge.isna().any()
    assert not (item.astype(str) == synth.NULL).any().any()
    assert str(head.total_judge.dtype) == "Int64" and str(head.retest_count.dtype) == "Int64"
    assert master.lower_limit.dtype == "float64"
    import pyarrow.parquet as pq

    f = next(tmp_path.glob("landing/inspection_item/**/*.parquet"))
    assert str(pq.read_schema(f).field("tested_at").type) == "timestamp[us]"  # Spark はナノ秒の日時を読めない


def test_presets_scale_up_to_tb():
    est = {k: synth.estimate(c)["csv_gb"] for k, c in synth.PRESETS.items()}
    assert est["s"] < 0.1 < est["m"] < est["l"] < est["tb"]
    assert 900 < est["tb"] < 1200  # 約1 TB


def test_four_inspection_types_and_testers(out):
    root, _ = out
    head = _read(root, "inspection_header")
    assert set(head.inspection_type) == set(synth.PROCS)
    assert head.tester_id.str.fullmatch(r"[A-Z]\d-L\d{2}-T[12]").all()


def test_one_tester_reads_low():
    """仕込み：L04 の E3 のテスタ T2 は、絶縁抵抗をいつも低めに出す（テスタの差）。"""
    cfg = synth.Config()
    parts = [synth.chunk(cfg, di, 3, 0) for di in range(3)]
    head = pd.concat([p["header"] for p in parts]).drop_duplicates(HKEY)
    item = pd.concat([p["item"] for p in parts]).drop_duplicates(IKEY)
    item = item.merge(head[HKEY + ["tester_id"]], on=HKEY)
    m = item[(item.inspection_process_code == "E3") & (item.item_code == "E3-002")]
    mean = pd.to_numeric(m.first_value, errors="coerce").groupby(m.tester_id).mean()
    assert mean["E3-L04-T2"] < mean["E3-L04-T1"] - 50


def test_every_item_has_a_real_spec_range_and_spread():
    """どの項目も、丸めたあとの規格の下限が上限より小さく、値にばらつきがある（Cpk が計算できる）。"""
    m = synth.master_frame(synth.Config())
    assert (m.lower_limit.astype(float) < m.upper_limit.astype(float)).all()
    assert not m.lower_limit.str.startswith("-0").any()
    item = synth.rows_for(synth.Config(), "item", (0, 0, 0), 0, 3)
    v = pd.to_numeric(item.first_value, errors="coerce")
    std = v.groupby(item.item_code).std()
    assert (std > 0).all(), std[std <= 0]
    ng = (item.first_judge == "1").groupby(item.item_code).mean()
    assert (ng < 0.05).all(), ng[ng >= 0.05]  # ふだんの NG はごくわずか（仕込みのない日・ライン）
