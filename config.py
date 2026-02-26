# config.py  (optimizer_data_preparation)

# ---------- Prediction file ----------
PREDICTION_FILE = r"E:\GuotaiHaitong Security\optimizer_data_preparation\data\raw_data\raw_lgbm_lambdarank_topk31_mv_100-20-20.csv"
ALPHA_COLUMN = "y_pre"

# ---------- Date range ----------
# None means auto-detect from prediction file
DATE_START = '20200703'  # e.g. "20200703"，这里一定需要是字符串类型
DATE_END = '20200731'    # e.g. "20200731"

# ---------- Benchmark ----------
TARGET_INDEX_CODE = "000300.SH"

# ---------- SQL (for sub-projects) ----------
SQL_SERVER = "."
SQL_DATABASE = "winddb1101"

# ---------- Sub-project paths ----------
MV_PROJECT_DIR = r"E:\GuotaiHaitong Security\calculate_daily_stock_mv"
INDUSTRY_PROJECT_DIR = r"E:\GuotaiHaitong Security\calculate_daily_stock_industry_map"
BENCH_PROJECT_DIR = r"E:\GuotaiHaitong Security\calculate_daily_AINDEX_weight"

# ---------- Output ----------
OUTPUT_ROOT = r"E:\GuotaiHaitong Security\optimizer_data_preparation\data\data_for_optimizer"
OUTPUT_NAME_PREFIX = None  # None -> auto: {timestamp}_{prediction_filename_stem}

# ---------- Code rules ----------
BJ_PREFIXES = ["82", "83", "87", "88", "889", "920"]
SH_PREFIXES = ["6"]
SZ_PREFIXES = ["0", "3"]

# ---------- Dedup & logging ----------
DEDUP_POLICY = "last"  # for duplicated (date, code)
WARN_ON_DUPLICATE = True
EMIT_LOG_CSV = True

# ---------- Output fields ----------
OUTPUT_FIELDS = [
    "date",
    "code",
    "alpha",
    "industry_code",
    "industry_name",
    "mce",
    "wbench",
]

# ---------- Other ----------
DROP_MISSING_INDUSTRY = True
