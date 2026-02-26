import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
import importlib.util

import pandas as pd

import config as user_config


def _load_module(module_name,  # 你想给这个伪造的模块起什么名字（比如 "config" 或 "MV_main"）。
                 file_path,  # 这个 Python 脚本在硬盘上的真实绝对路径。
                 register=False): # 是否要把这个伪造的身份登记在册（默认不登记）
    '''
    强行从硬盘上的一个绝对路径，凭空捏造出一个可以运行的模块。
    '''
    spec = importlib.util.spec_from_file_location(module_name, file_path) # 找到可以运行模块的具体的位置
    module = importlib.util.module_from_spec(spec) # 在内存中给这个模块设置一份空地
    if register: # 如果允许登记，则在系统中记录这个登记的位置是合法的
        sys.modules[module_name] = module
    spec.loader.exec_module(module)  # type: ignore 真实在这个位置注入运行模块的内容
    return module


def _scan_date_range(pred_path):
    # 寻找alpha文件当中的起止日期，因为alpha文件非常大，一次读取可能出现OOM，所以后续使用分块读取的方法得到
    min_date = None
    max_date = None
    for chunk in pd.read_csv(pred_path, 
                             usecols=["date"], # 只读取 "date" 这一列。
                             dtype={"date": str}, # 强制把日期当成字符串读取（比如 "20200703"）。这避免了 Pandas 错误地把它解析成数字或花费额外时间转换时间格式，而且字符串的按位比较（字母表顺序）刚好等同于日期的先后顺序。
                             chunksize=1_000_000): # 每次只读取 100 万行数据。
        if chunk.empty: # 如果这一块（chunk）碰巧是空的，就跳过，继续看下一块。
            continue
        # 找出当前这 100 万行数据里的最早日期（cmin）和最晚日期（cmax）。
        cmin = chunk["date"].min()
        cmax = chunk["date"].max()
        # 更新最大最小记录
        if min_date is None or cmin < min_date:
            min_date = cmin
        if max_date is None or cmax > max_date:
            max_date = cmax
    return min_date, max_date


def _read_predictions(pred_path, start_date, end_date, alpha_col):
    chunks = []
    usecols = ["date", "code", alpha_col]
    for chunk in pd.read_csv(pred_path, usecols=usecols, dtype={"date": str, "code": str}, chunksize=1_000_000):
        if start_date:
            chunk = chunk[chunk["date"] >= start_date]
        if end_date:
            chunk = chunk[chunk["date"] <= end_date]
        if not chunk.empty:
            chunks.append(chunk)
    if not chunks:
        return pd.DataFrame(columns=usecols)
    return pd.concat(chunks, ignore_index=True)


def _normalize_code(raw_code, bj_prefixes, sh_prefixes, sz_prefixes):
    if raw_code is None or (isinstance(raw_code, float) and pd.isna(raw_code)):
        return None
    s = str(raw_code).strip()
    m = re.search(r"(\d{6})", s)
    if not m:
        return None
    num = m.group(1)

    # BJ: check 3-digit prefixes first
    if num.startswith(tuple([p for p in bj_prefixes if len(p) == 3])):
        return f"{num}.BJ"
    if num[:2] in [p for p in bj_prefixes if len(p) == 2]:
        return f"{num}.BJ"
    if num[0] in sh_prefixes:
        return f"{num}.SH"
    if num[0] in sz_prefixes:
        return f"{num}.SZ"
    return None


def _find_latest_output_dir(output_root, pattern):
    '''
    _find_latest_output_dir 的 Docstring
    
    :param output_root: 你要去哪里找，即目标根目录
    :param pattern: 你要找什么特征的名字

    在指定的总目录（output_root）下，找出一个名字里包含特定特征（pattern），并且是最新生成（修改时间最近）的那个文件夹，然后把它的路径交给你。
    '''
    if not os.path.isdir(output_root): # 检查总目录是否存在
        return None
    candidates = [] # 准备一个空列表，用来记录符合条件的“候选文件夹”。
    for name in os.listdir(output_root): # 扫描这个目录下的所有文件
        full = os.path.join(output_root, name) # 拼成每个文件的绝对路径
        if not os.path.isdir(full): # 看文件夹，如果扫到的是普通的文本文件或 CSV 文件，直接跳过（continue）。
            continue # 如果它不是文件夹（可能是个 .csv 文件），直接中断当前的这一轮循环，不管下面的代码了，立刻回到 for 循环开头去拿下一个 name。
        if pattern and pattern not in name: # 如果是文件夹，看看这个文件夹的名字里，有没有我们想要的特征标签（比如 _000300.SH_20200703-20200731）。如果没有，也直接跳过。
            continue # 如果名字里没有我们要找的特征，说明不是我们要的数据，同样立刻中断当前轮次，跳去检查下一个。
        mtime = os.path.getmtime(full) # 如果代码能走到这里，说明 full 既是一个文件夹，名字又匹配。此时调用操作系统功能，获取这个文件夹的“最后修改时间（Modified Time）”。它返回的是一个数字时间戳（数字越大，时间越新）。
        candidates.append((mtime, full)) # 把刚获取到的“修改时间”和“完整路径”打包成一个元组 Tuple，格式如 (时间戳, 路径)，然后塞进之前准备好的 candidates 列表里。
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True) # 告诉电脑，按小包裹（元组）里的第 0 个元素（也就是刚才存进去的修改时间 mtime）来作为排序依据。reverse=True：告诉电脑要倒序排，也就是从大到小。这样一来，时间戳最大的（也就是最新鲜的）就会被排在列表的最前面。
    return candidates[0][1] #功能：candidates[0] 拿到了排在第一位的那个小包裹（即最新文件夹的元组）。然后 [1] 取出了这个包裹里的第 1 个元素（也就是完整的文件夹路径）。最后，把这个路径交还给主程序，任务圆满完成！


def _ensure_project_output(project_dir, # 子项目代码在哪（比如算市值的代码路径）。
                           pattern,  # 我们要找的文件夹名字特征（比如包含日期和指数）。
                           start_date,  # 数据起始和结束的日期。
                           end_date,  
                           overrides,  # 一个“魔法字典”，里面装满了要强行修改子项目的配置参数。
                           project_key): # 给这个任务起的代号（比如 "MV"），主要为了打印日志好看。
    output_root = os.path.join(project_dir, "Output") # 找到每个组件的输出的文件夹
    existing = _find_latest_output_dir(output_root, pattern) # 看看有没有可以直接用的路径，如果有，直接拿过来用即可
    if existing: # 如果有，直接拿过来用即可
        # 如果真的存在，验证开头和结尾的csv文件是否真的存在
        start_file = os.path.join(existing, f"{start_date}.csv")
        end_file = os.path.join(existing, f"{end_date}.csv")
        if os.path.exists(start_file) and os.path.exists(end_file): # 如果都存在，则返回用的这个路径
            print(f"[{project_key}] Using existing output: {existing}")
            return existing
    # 如果没有现成的路径，则调用已有的项目，生成对应的数据
    print(f"[{project_key}] Output missing, triggering project run...")
    _run_project(project_dir, overrides, project_key) # 调用已有的项目
    # 再次安全检查，新跑一个文件之后应该能够生成符合搜寻条件的文件夹
    created = _find_latest_output_dir(output_root, pattern)
    if not created:
        raise RuntimeError(f"[{project_key}] Failed to locate output after run.")
    return created


def _run_project(project_dir, 
                 overrides, # 之前的魔法字典，用来给向子项目传递参数，而不覆盖
                 project_key):

    '''
    这段代码通过动态挂载、篡改配置、执行后抹除痕迹的方式，完美实现了一个 Python 脚本去“寄生”并运行另一个独立的 Python 项目。
    '''
    
    # Temporarily inject project modules
    # 这是特工潜入前的第一步备份。Python 把当前正在运行的所有模块都记在 sys.modules 这个字典里。
    # 由于我们要去运行的子项目里很可能也含有叫 "config"、"data_provider"、"core_engine" 的文件，为了防止待会儿把主程序自己的同名模块给覆盖掉，我们先把这三个模块目前的“状态”悄悄备份到 saved_modules 这个变量里。
    # 这几个名称在每个子项目中会出现重名。
    # sys.modules：这是 Python 底层的一个大字典，里面记录了当前程序已经导入过的所有模块（相当于一张“已登记访客名单”）。
    # .get(name)：去这张名单里查。查到了就返回那个访客（模块对象），查不到也不会报错，而是默默返回一个 None。
    saved_modules = {name: sys.modules.get(name) for name in ["config", "data_provider", "core_engine"]}
    saved_sys_path = list(sys.path) # 功能：这是第二步备份。sys.path 是 Python 寻找代码文件的“导航路线图”。把它原封不动地抄写一份存入 saved_sys_path，准备行动结束后的恢复。
    try: # 如果try发生崩溃，那么跳转到finally中执行 
        '''
        篡改系统的寻路导航！ sys.path 是一个列表，Python 遇到 import xyz 时，会按列表顺序挨个路径去找。insert(0, ...) 是把子项目的路径强行插到了最前面的 0 号位（VIP 最高优先级）。这样一来，子项目里写的 import config 就会优先载入子项目自己的配置，而不是误加载主程序的
        '''
        sys.path.insert(0, project_dir)

        # 精准定位目标。拼凑出子项目内部那个 config.py 文件的绝对路径。
        config_path = os.path.join(project_dir, "config.py")

        '''
        调用底层的动态加载工具 _load_module，把子项目的 config.py 强制加载进内存，存放到变量 config_mod 中。register=True 意味着同时把它登记在 Python 的“访客名单”（sys.modules）里，正式伪装成了当前环境下的合法 config 模块。
        '''
        config_mod = _load_module("config", config_path, register=True) # 以config为module名称，从对应位置加载文件内容
        # 以之前设置好的替代字典中的参数去替换config中的参数
        for key, value in overrides.items(): # 打开我们带来的“魔法字典”（overrides，比如里面装着我们想要的新起止日期 START_DATE 和 END_DATE），准备开始循环遍历里面的每一个键值对。
            setattr(config_mod.Config, key, value) # setattr 是 Python 的高级内置函数。它直接去修改内存中刚刚加载的那个 config_mod 里的 Config 类，把原有的属性（比如默认的时间）强行替换成我们在 overrides 里指定的值。子项目根本察觉不到，它的核心配置已经被掉包了。
        '''
        调用底层的动态加载工具 _load_module，把子项目的 main.py 强制加载进内存，存放到变量 main_mod 中。register=True 意味着同时把它登记在 Python 的“访客名单”（sys.modules）里，正式伪装成了当前环境下的合法 config 模块。
        '''
        main_path = os.path.join(project_dir, "main.py") # 找到真实的想要调取的main的路径
        main_mod = _load_module(f"{project_key}_main", main_path) #调用动态加载工具，把子项目的 main.py 也装载进内存。为了防止它和主程序的 main 发生冲突，这里极其机智地给它戴了个面具（赋予了一个新名字，比如传入的 project_key 是 "MV"，那它在内存里的名字就是 "MV_main"）。没有register=True的原因是main只是一个启动入口，不涉及到参数的寻找。参数的寻找在config里面。
        if not hasattr(main_mod, "run"): # 发射前的最后一次安全检查。使用 Python 的内置函数 hasattr（has attribute）来探测刚刚加载进来的 main_mod 里面，有没有一个叫 run 的函数（因为这是你们约定俗成的启动入口）。
            raise RuntimeError(f"[{project_key}] main.py has no run()")
        main_mod.run() # 覆写修改完config之后，跑
    # 在 Python 中，接在 try 后面的 finally 代码块具有最高执行优先级。这意味着：无论刚才执行子项目时是顺利拿到数据，还是遇到报错直接崩溃了，这段代码都绝对会被强制执行。它的唯一任务就是打扫战场，假装一切都没发生过。
    finally:
        # Restore modules and sys.path，把为了调用子模块而修改的变量恢复为原样
        # 功能：特工掏出了在行动最开始偷偷记下的“现场快照”（也就是那个装着 "config", "data_provider", "core_engine" 初始状态的字典）。然后开始循环，挨个检查这几个名字（name）和它们对应的原始状态（mod）。
        for name, mod in saved_modules.items():
            if mod is None: # 比对快照。如果快照上显示这个模块当时的状态是 None（空），这意味着什么？意味着在特工潜入之前，主程序的内存里根本就不存在这个模块。
                # 既然本来没有，那现在系统里多出来的这个同名模块，肯定是我们刚才为了骗过子项目而强行装载的伪装者。所以，果断使用 pop 方法，将它从 Python 的全局访客登记簿（sys.modules）里彻底删掉。（第二个参数 None 是一种安全删除机制，意思是如果没找到这个要删的名字，也不要报错）。指纹抹除完毕！
                sys.modules.pop(name, None)
            else: # 反之，如果快照显示这个状态不是空，说明在潜入之前，主程序本来就已经拥有了自己的同名模块（比如主程序自己的 config）。
                sys.modules[name] = mod # 那就把当初备份好的原版正品（mod），重新放回 sys.modules 字典的对应位置里。把刚才篡改过的假货给顶替掉。完美物归原主！
        sys.path = saved_sys_path # 撤退前的最后一步！把控制 Python 去哪找代码的“寻路导航图”（sys.path），直接替换回我们行动前一比一复刻的原版路线图 saved_sys_path。这样一来，刚才强行插在第 0 号位（最高优先级）的子项目路径，瞬间就灰飞烟灭了。


def _read_industry(day_path):
    df = pd.read_csv(day_path, dtype=str)
    df = df.rename(columns={
        "S_INFO_WINDCODE": "code",
        "INDUSTRY_CODE": "industry_code",
        "INDUSTRY_NAME": "industry_name",
    })
    return df[["code", "industry_code", "industry_name"]]


def _read_mv(day_path):
    df = pd.read_csv(day_path, dtype=str)
    df = df.rename(columns={
        "S_INFO_WINDCODE": "code",
        "Z_SCORE": "mce",
    })
    df["mce"] = pd.to_numeric(df["mce"], errors="coerce")
    return df[["code", "mce"]]


def _read_bench(day_path):
    df = pd.read_csv(day_path, dtype=str)
    df = df.rename(columns={
        "S_CON_WINDCODE": "code",
        "WEIGHT": "wbench",
    })
    df["wbench"] = pd.to_numeric(df["wbench"], errors="coerce")
    return df[["code", "wbench"]]


def main():

    '''
    main 的 Docstring
    输入：一个alpha文件
    输出：根据alpha文件的信息去数据库中调用信息，整合成一个文件供下游优化器使用
    '''
    # 获取整体运行的参数
    # 使用了 Python 内置的 argparse 库，让你可以直接在终端（命令行）运行脚本时动态传入参数，而不需要每次都去修改代码。
    parser = argparse.ArgumentParser() # 创建一个参数解析器对象。你可以把它想象成一个“门卫”，专门负责接收和整理你在命令行输入的指令。
    # 这个门卫注意如下三个参数
    parser.add_argument("--start", type=str, default=None) # 开始日期
    parser.add_argument("--end", type=str, default=None) # 结束日期
    parser.add_argument("--prediction-file", type=str, default=None) # 需要处理的alpha文件
    args = parser.parse_args() # 这一步是让门卫正式开始工作，读取你在命令行输入的所有内容，把它们打包存放在 args 这个变量里。

    prediction_file = args.prediction_file or user_config.PREDICTION_FILE # 优先使用命令参数传递的文件目录，否则使用配置文件中的文件目录
    if not os.path.exists(prediction_file): # 如果目录都没有则报错
        raise FileNotFoundError(f"Prediction file not found: {prediction_file}")

    date_start = args.start if args.start else user_config.DATE_START # 同理优先命令参数传递，否则配置文件的参数
    date_end = args.end if args.end else user_config.DATE_END

    if not date_start or not date_end: # 如果有起始或者终止日期没有，默认使用alpha文件中的起止日期
        scan_start, scan_end = _scan_date_range(prediction_file)
        date_start = date_start or scan_start # 优先命令行传递的参数，否则就是alpha文件中找到的时间起止区间
        date_end = date_end or scan_end

    if not date_start or not date_end:# 如果都没有则报错
        raise RuntimeError("Failed to resolve date range.")

    pred_stem = os.path.splitext(os.path.basename(prediction_file))[0] # basename是指最后的文件名，[0]代表把后缀去掉
    run_ts = datetime.now().strftime("%Y%m%d_%H%M%S") # 获取当前系统时间，并格式化为时间戳。
    output_name = user_config.OUTPUT_NAME_PREFIX or f"{run_ts}_{pred_stem}" # 优先采用config里的文件名称，否则以系统运行时间加上数据集名称的格式命名存储的文件夹
    output_dir = os.path.join(user_config.OUTPUT_ROOT, output_name) # 拼接整个路径
    os.makedirs(output_dir, exist_ok=True)

    run_config = {
        "prediction_file": prediction_file, # 原始的预测数据文件路径（也就是你的 Alpha 因子文件）。
        "alpha_column": user_config.ALPHA_COLUMN, # 告诉程序预测文件里的哪一列代表 Alpha 分数（在你的配置里是 "y_pre"）。
        "date_start": date_start, # 本次处理的数据起始日期。
        "date_end": date_end, # 本次处理的数据结束日期。
        "target_index_code": user_config.TARGET_INDEX_CODE, # 目标基准指数的代码（比如 "000300.SH" 沪深300），用来计算股票相对于基准的权重。
        "sql_server": user_config.SQL_SERVER, # 背后需要连接的 SQL 数据库服务器，供其他子项目拉取底层数据使用。
        "sql_database": user_config.SQL_DATABASE, # 数据库名称
        # 三个组件的路径，用来分别生成每日股票市值、每日行业映射、基准指数的成分的权重
        "mv_project_dir": user_config.MV_PROJECT_DIR, # 市值主要经过了log 三倍中位数去极值 标准化
        "industry_project_dir": user_config.INDUSTRY_PROJECT_DIR, # 中信一级指标映射
        "bench_project_dir": user_config.BENCH_PROJECT_DIR, # 成分股权重
        "output_root": user_config.OUTPUT_ROOT, # 结果最终保存的根目录
        "output_dir": output_dir, # 本次运行专属生成的子文件夹路径。
        "bj_prefixes": user_config.BJ_PREFIXES, # 北交所代码识别规则 从CN转为BJ
        "sh_prefixes": user_config.SH_PREFIXES, # 上交所 CN转SH
        "sz_prefixes": user_config.SZ_PREFIXES, # 深交所 CN转SZ
        "dedup_policy": user_config.DEDUP_POLICY, # 数据去重策略（比如配置里的 "last"，表示如果同一天同一只股票出现多次，保留最后一条）。
        "warn_on_duplicate": user_config.WARN_ON_DUPLICATE, # 遇到重复数据时是否在终端打印警告
        "emit_log_csv": user_config.EMIT_LOG_CSV, # 是否在输出目录中生成一个记录对齐日志的 CSV 文件。
        "output_fields": user_config.OUTPUT_FIELDS, # 最终输出的 CSV 文件里需要保留哪些列（如日期、代码、Alpha、行业、市值等）。
        "drop_missing_industry": user_config.DROP_MISSING_INDUSTRY, # 
        "run_time": run_ts, # 记录程序开始运行的具体时间戳。
    }
    # 把本次运行的配置写入json文件便于保存
    with open(os.path.join(output_dir, "run_config.json"), "w", encoding="utf-8") as f:
        json.dump(run_config, f, ensure_ascii=False, indent=2)

    # Ensure sub-project outputs exist
    '''
    这里定义了三个字符串模板，相当于特征标签。比如，如果是跑 20200703 到 20200731 的数据，mv_pattern 就会变成 _DQ_MV_20200703-20200731。
    程序稍后会去市值子项目的输出文件夹里，寻找名字里包含这段特定字符的文件夹，看看我们需要的数据是不是刚好已经被别人（或之前）跑出来了。
    只有指数和时间区间完全对应（重合）才会不再调用生成新的数据
    '''
    mv_pattern = f"_DQ_MV_{date_start}-{date_end}"
    ind_pattern = f"_stock_industry_map_{date_start}-{date_end}"
    bench_pattern = f"_{user_config.TARGET_INDEX_CODE}_{date_start}-{date_end}"
    # 调用已有数据或者调用子项目跑出新的数据，得到一段时间区间的市值数据，返回一个地址
    mv_output = _ensure_project_output(
        user_config.MV_PROJECT_DIR,
        mv_pattern,
        date_start,
        date_end,
        {
            "SQL_SERVER": user_config.SQL_SERVER,
            "SQL_DATABASE": user_config.SQL_DATABASE,
            "START_DATE": date_start,
            "END_DATE": date_end,
        },
        "MV",
    )
    # 调用已有数据或者调用子项目跑出新的数据，得到一段时间区间交易日的每天股票行业映射，返回一个地址
    ind_output = _ensure_project_output(
        user_config.INDUSTRY_PROJECT_DIR,
        ind_pattern,
        date_start,
        date_end,
        {
            "SQL_SERVER": user_config.SQL_SERVER,
            "SQL_DATABASE": user_config.SQL_DATABASE,
            "START_DATE": date_start,
            "END_DATE": date_end,
        },
        "INDUSTRY",
    )
    # 调用已有数据或者调用子项目跑出新的数据，计算并得到一段时间区间交易日的每天股票在指定指数上的股票权重，返回一个地址
    bench_output = _ensure_project_output(
        user_config.BENCH_PROJECT_DIR,
        bench_pattern,
        date_start,
        date_end,
        { # 这个就是override魔法字典，用这个参数去调用子项目运行
            "SQL_SERVER": user_config.SQL_SERVER,
            "SQL_DATABASE": user_config.SQL_DATABASE,
            "START_DATE": date_start,
            "END_DATE": date_end,
            "TARGET_INDEX_CODE": user_config.TARGET_INDEX_CODE,
        },
        "BENCH",
    )

    # 读取alpha数据，并对alpha数据进行处理，包括去重处理然后和之前得到的几个类型的数据连起来
    print("Loading prediction data...")
    pred_df = _read_predictions(prediction_file, date_start, date_end, user_config.ALPHA_COLUMN) # 分块读取
    if pred_df.empty:
        print("No prediction data in the specified date range. Exiting.")
        return

    # 在开始剔除任何坏数据之前，先用 Pandas 的 groupby 按日期分组，然后用 size() 数一数每天到底有多少条原始预测数据。
    # Raw counts by date (before any cleaning)
    raw_counts = pred_df.groupby("date").size().to_dict()

    # 将 -CN 转换为 .SH .SZ .BJ
    # Normalize code
    pred_df["code"] = pred_df["code"].apply(
        lambda x: _normalize_code(x, user_config.BJ_PREFIXES, user_config.SH_PREFIXES, user_config.SZ_PREFIXES)
    )
    invalid_mask = pred_df["code"].isna() # 生成一个“布尔掩码（Boolean Mask）”。它像一个扫描仪，检查 code 列每一行是不是缺失值（isna()）。结果是一个全是 True（坏代码）和 False（好代码）的序列。
    invalid_counts = pred_df.loc[invalid_mask].groupby("date").size().to_dict() # 把坏数据单独挑出来统计
    pred_df = pred_df.loc[~invalid_mask].copy() # 真正执行删除操作。~ 在 Pandas 里代表“取反”。所以 ~invalid_mask 选中的就是所有正常的、好代码的行。

    # 安全性检查与去重，防止出现某个日期某只股票出现两个alpha值，如果出现，打印出相关的情况然后取last出现的alpha
    # Duplicates by (date, code)
    dup_mask = pred_df.duplicated(subset=["date", "code"], keep="last") # 如果同一天同一只股票出现了两次，我们保留最后出现的那一次（last），把前面出现的标记为 True（也就是当成重复的废品）。因为在生成数据的习惯中，越靠后的通常是经过修正的最新数据。
    dup_counts = pred_df.loc[dup_mask].groupby("date").size().to_dict() # 把刚刚标记为 True（重复）的行单独拿出来，按天（date）分组并数一数每天有多少个重复项，最后存成字典 dup_counts，用来写进最终的对齐日志里。
    if user_config.WARN_ON_DUPLICATE and any(dup_counts.values()):
        print(f"[Warn] Duplicates detected. Total removed: {dup_mask.sum()}")
    pred_df = pred_df.loc[~dup_mask].copy() # 真正执行删除操作。~ 在 Pandas 里代表“取反”。

    # 准备记录删除情况
    # Sort dates
    all_dates = sorted(raw_counts.keys()) # 记录原始日期

    alignment_logs = []

    # 按天开始准备每一天的数据，准备每天填入准备的数据
    for date in all_dates:
        df_day = pred_df[pred_df["date"] == date].copy() # 从庞大的总表 pred_df 中，利用条件筛选 pred_df["date"] == date，把仅仅属于今天这一天的所有股票预测数据给单独“切”出来，赋值给局部变量 df_day。
        # 定义一个字典用来记录删去条目的情况
        log = {
            #
            "date": date,
            "raw_pred_count": raw_counts.get(date, 0),
            "dup_count": dup_counts.get(date, 0),
            "dup_removed_count": dup_counts.get(date, 0),
            "code_invalid_count": invalid_counts.get(date, 0),
            # 
            "industry_missing_count": 0,
            "mv_missing_count": 0,
            "bench_missing_count": 0,
            "final_universe_count": 0,
            "wbench_sum_before": 0.0,
            "wbench_sum_after": 0.0,
        }

        # 防止某一天全是空的情况，单独打印出这一天
        if df_day.empty:
            print(f"[{date}] No valid prediction rows after cleaning.")
            alignment_logs.append(log)
            continue

        # 将每天的股票的所属中信一级行业进行拼接
        # 如果某天的某只股票找不到一级行业映射，那么删除这一天的股票
        ind_path = os.path.join(ind_output, f"{date}.csv") # 找到对应位置的行业映射数据
        # 防卫式编程。调用操作系统功能，去硬盘上看一眼这个文件是不是真的在。
        if not os.path.exists(ind_path):
            print(f"[{date}] Industry file missing: {ind_path}. Skipping date.")
            alignment_logs.append(log)
            continue
        ind_df = _read_industry(ind_path)
        before = len(df_day)
        df_day = df_day.merge(ind_df, on="code", how="inner") # 如果一只股票既有预测分数，又有行业归属 则保留，数据拼接成功。
        log["industry_missing_count"] = before - len(df_day) # 统计丢弃前和丢弃后的数量，从而记录当天股票的行业映射有多少不成功的
        # 打印特殊情况并跳过
        if df_day.empty:
            print(f"[{date}] All rows dropped due to missing industry.")
            alignment_logs.append(log)
            continue

        # 将每天股票的市值进行拼接
        mv_path = os.path.join(mv_output, f"{date}.csv")
        # 文件缺失检查，文件缺失就直接跳过这一天
        if not os.path.exists(mv_path):
            print(f"[{date}] MV file missing: {mv_path}. Skipping date.")
            alignment_logs.append(log)
            continue
        mv_df = _read_mv(mv_path)
        before = len(df_day)
        # 只有当一只股票既在预测表里，又在市值表里时，它才会被保留下来。如果某只股票我们有预测分数，但今天唯独查不到它的市值，这行数据就会在合并的过程中被直接丢弃。
        df_day = df_day.merge(mv_df, on="code", how="inner")
        log["mv_missing_count"] = before - len(df_day) # 统计丢失情况

        if df_day.empty:
            print(f"[{date}] All rows dropped due to missing MV.")
            alignment_logs.append(log)
            continue

        # 将每天的股票的每只股票的基准权重进行拼接
        bench_path = os.path.join(bench_output, f"{date}.csv")
        # 防御性编程检查是否存在
        if not os.path.exists(bench_path):
            print(f"[{date}] Bench file missing: {bench_path}. Skipping date.")
            alignment_logs.append(log)
            continue
        bench_df = _read_bench(bench_path)
        df_day = df_day.merge(bench_df, on="code", how="left") # 拼接，不再用inner，因为多数股票不再指数内是正常现象，需要保留，保留之后再用0进行填充即可
        log["bench_missing_count"] = df_day["wbench"].isna().sum() # 计“今天我们的预测池里，有多少只股票是不属于基准指数成分股的”
        df_day["wbench"] = df_day["wbench"].fillna(0.0) # 把所有找不到权重的空值（NaN），统一用 0.0 填补（fillna）

        # 重新计算权重，因为可能由于之前删除股票导致权重之和不再为1
        sum_before = df_day["wbench"].sum()
        log["wbench_sum_before"] = float(sum_before) # 记录之前
        if sum_before > 0:
            df_day["wbench"] = df_day["wbench"] / sum_before # 调整
        sum_after = df_day["wbench"].sum() # 记录之后
        log["wbench_sum_after"] = float(sum_after)

        # Final fields
        df_day["alpha"] = pd.to_numeric(df_day[user_config.ALPHA_COLUMN], errors="coerce") # 转换数据类型。errors="coerce" 是一个非常精髓的设定：如果原始数据里不小心混入了文本（比如写着 "N/A" 或 "计算失败"），程序不会崩溃报错，而是强制把它变成 NaN（空值），留给下一步去清理。
        df_day["mce"] = df_day["mce"]
        df_day["code"] = df_day["code"].astype(str) # 转换为字符串
        df_day["date"] = df_day["date"].astype(str) # 转换为字符串

        # 再次防御，alpha和市值如果有出现空，则直接删除掉这个样本
        before = len(df_day)
        df_day = df_day.dropna(subset=["alpha", "mce"])
        dropped_nan = before - len(df_day)
        if dropped_nan > 0:
            print(f"[{date}] Dropped {dropped_nan} rows due to NaN alpha/mce.") # 打印删除了多少行

        log["final_universe_count"] = len(df_day) # 记录最终的天数

        print(
            f"[{date}] Raw pred: {log['raw_pred_count']} | Dups removed: {log['dup_removed_count']} | "
            f"Invalid code: {log['code_invalid_count']} | Industry drop: {log['industry_missing_count']} | "
            f"MV drop: {log['mv_missing_count']} | Bench missing: {log['bench_missing_count']} | "
            f"Final: {log['final_universe_count']} | wbench sum: {log['wbench_sum_before']:.6f} -> {log['wbench_sum_after']:.6f}"
        )

        # 将这天的合并数据进行保存
        out_path = os.path.join(output_dir, f"{date}.csv")
        df_day[user_config.OUTPUT_FIELDS].to_csv(out_path, index=False, encoding="utf-8-sig")

        alignment_logs.append(log)

    # 每天的数据生成之后，保存整体的特殊处理的结果，主要是每步删除的记录文件
    if user_config.EMIT_LOG_CSV:
        log_path = os.path.join(output_dir, "alignment_log.csv")
        pd.DataFrame(alignment_logs).to_csv(log_path, index=False, encoding="utf-8-sig")

    print(f"Done. Output saved to: {output_dir}")


if __name__ == "__main__":
    main()
