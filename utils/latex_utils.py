"""
LaTeX関連のユーティリティ

LaTeXの依存関係チェック、コンパイル、文法チェックを行います。
"""

import os
import subprocess
import shutil
from typing import Tuple, List, Optional
from pathlib import Path


def check_latex_dependencies() -> Tuple[bool, List[str]]:
    """
    LaTeX関連の依存関係をチェックする

    Returns:
        (全て利用可能か, 利用可能なツールのリスト)
    """
    # 日本語LaTeX（jsarticle）にはuplatexまたはplatexが必要
    tools = ['uplatex', 'dvipdfmx', 'chktex']
    available = []
    missing = []

    for tool in tools:
        if shutil.which(tool):
            available.append(tool)
        else:
            missing.append(tool)

    all_available = len(missing) == 0

    if missing:
        print(f"警告: 以下のツールが見つかりません: {', '.join(missing)}")
        print("LaTeX機能が制限される可能性があります")

    return all_available, available


def check_latex_syntax(
    tex_content: str,
    temp_dir: str = "/tmp/guideline_latex"
) -> Tuple[bool, List[str]]:
    """
    chktexを使用してLaTeX文法をチェックする

    Args:
        tex_content: チェックするLaTeXコンテンツ
        temp_dir: 一時ファイルを保存するディレクトリ

    Returns:
        (エラーがないか, エラーメッセージのリスト)
    """
    if not shutil.which('chktex'):
        return True, ["chktexが利用できません"]

    # 一時ディレクトリの作成
    Path(temp_dir).mkdir(parents=True, exist_ok=True)
    temp_file = os.path.join(temp_dir, "temp_check.tex")

    try:
        # 一時ファイルに書き込み
        with open(temp_file, 'w', encoding='utf-8') as f:
            f.write(tex_content)

        # chktexを実行
        result = subprocess.run(
            ['chktex', '-q', '-v0', temp_file],
            capture_output=True,
            text=True,
            timeout=30
        )

        # エラーメッセージを解析
        errors = []
        if result.returncode != 0 or result.stdout.strip():
            for line in result.stdout.splitlines():
                if line.strip():
                    errors.append(line)

        return len(errors) == 0, errors

    except subprocess.TimeoutExpired:
        return False, ["chktexがタイムアウトしました"]
    except Exception as e:
        return False, [f"chktex実行エラー: {str(e)}"]
    finally:
        # 一時ファイルを削除
        if os.path.exists(temp_file):
            os.remove(temp_file)


def compile_latex_to_pdf(
    tex_content: str,
    output_path: str,
    temp_dir: str = "/tmp/guideline_latex",
    max_iterations: int = 3
) -> Tuple[bool, Optional[str], List[str]]:
    """
    LaTeXをPDFにコンパイルする（日本語LaTeX: uplatex + dvipdfmx）

    Args:
        tex_content: LaTeXコンテンツ
        output_path: 出力PDFのパス
        temp_dir: 一時ディレクトリ
        max_iterations: uplatexの最大実行回数（参照解決のため）

    Returns:
        (成功したか, PDFパス, エラーメッセージのリスト)
    """
    if not shutil.which('uplatex'):
        return False, None, ["uplatexが利用できません。日本語LaTeX（pLaTeX2e）環境をインストールしてください。"]

    if not shutil.which('dvipdfmx'):
        return False, None, ["dvipdfmxが利用できません。"]

    # 一時ディレクトリの作成
    Path(temp_dir).mkdir(parents=True, exist_ok=True)
    temp_tex = os.path.join(temp_dir, "guideline.tex")
    temp_dvi = os.path.join(temp_dir, "guideline.dvi")
    temp_pdf = os.path.join(temp_dir, "guideline.pdf")

    try:
        # LaTeXファイルを書き込み
        with open(temp_tex, 'w', encoding='utf-8') as f:
            f.write(tex_content)

        errors = []

        # uplatexを複数回実行（参照解決のため）
        for i in range(max_iterations):
            result = subprocess.run(
                ['uplatex', '-interaction=nonstopmode', '-halt-on-error', 'guideline.tex'],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                timeout=60
            )

            if result.returncode != 0:
                # エラーログを解析
                for line in result.stdout.splitlines():
                    if 'Error' in line or '!' in line:
                        errors.append(line)
                return False, None, errors

        # DVIが生成されたか確認
        if not os.path.exists(temp_dvi):
            return False, None, ["DVIファイルが生成されませんでした"]

        # dvipdfmxでDVIをPDFに変換
        result = subprocess.run(
            ['dvipdfmx', 'guideline.dvi'],
            cwd=temp_dir,
            capture_output=True,
            text=True,
            timeout=30
        )

        if result.returncode != 0:
            for line in result.stdout.splitlines() + result.stderr.splitlines():
                if line.strip():
                    errors.append(line)
            return False, None, errors

        # PDFが生成されたか確認
        if not os.path.exists(temp_pdf):
            return False, None, ["PDFファイルが生成されませんでした"]

        # 出力先にコピー
        output_dir = os.path.dirname(output_path)
        if output_dir:
            Path(output_dir).mkdir(parents=True, exist_ok=True)
        shutil.copy(temp_pdf, output_path)

        return True, output_path, []

    except subprocess.TimeoutExpired:
        return False, None, ["LaTeXコンパイルがタイムアウトしました"]
    except Exception as e:
        return False, None, [f"PDFコンパイルエラー: {str(e)}"]


def create_latex_document(
    title: str,
    chapters: List[Tuple[str, str]],
    preamble: Optional[str] = None
) -> str:
    """
    完全なLaTeX文書を生成する

    Args:
        title: 文書タイトル
        chapters: (章タイトル, 章内容)のリスト
        preamble: カスタムプリアンブル（省略時はデフォルト）

    Returns:
        完全なLaTeX文書
    """
    if preamble is None:
        # uplatexを使用する場合、documentclassのオプションからuplatexを削除
        preamble = r"""\documentclass[a4paper,11pt]{jsarticle}
\usepackage{geometry}
\geometry{left=25mm,right=25mm,top=30mm,bottom=30mm}
\usepackage{hyperref}
\usepackage{footnote}
\usepackage{enumitem}
\usepackage{fancyhdr}

\hypersetup{
    colorlinks=true,
    linkcolor=blue,
    filecolor=magenta,
    urlcolor=cyan,
    pdftitle={""" + title + r"""},
    pdfauthor={金融庁}
}
"""

    # カスタムタイトルページを作成
    custom_titlepage = r"""
\begin{titlepage}
    \centering
    \vspace*{\fill}

    % タイトル
    {\Huge\bfseries """ + title + r""" \par}

    \vspace{3cm}

    % 著者
    {\Large 金融庁 \par}

    \vspace{1cm}

    % 日付
    {\large \today \par}

    \vspace*{\fill}
\end{titlepage}
"""

    document_parts = [
        preamble,
        r"\begin{document}",
        custom_titlepage,
        r"\tableofcontents",
        r"\newpage",
        ""
    ]

    # 各章を追加
    for chapter_title, chapter_content in chapters:
        document_parts.append(f"\\section{{{chapter_title}}}")
        document_parts.append(chapter_content)
        document_parts.append("")

    document_parts.append(r"\end{document}")

    return "\n".join(document_parts)
