"""
初期設定フェーズのノード実装
"""

import json
import os
from typing import Dict, Any
from pathlib import Path

from state import PipelineState
from utils import check_latex_dependencies


def load_background_data_node(state: PipelineState) -> Dict[str, Any]:
    """
    背景データを読み込むノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    background_dir = state["background_dir"]
    background_data = []

    try:
        # 背景データディレクトリ内のJSONファイルを読み込む
        data_dir = Path(background_dir)

        if not data_dir.exists():
            return {
                "errors": [f"背景データディレクトリが見つかりません: {background_dir}"],
                "logs": ["背景データの読み込みに失敗しました"]
            }

        json_files = list(data_dir.glob("*.json"))

        if not json_files:
            return {
                "errors": [f"背景データが見つかりません: {background_dir}"],
                "logs": ["背景データの読み込みに失敗しました"]
            }

        for json_file in json_files:
            # themes.jsonは除外（自動生成されるファイル）
            if json_file.name == "themes.json":
                continue

            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

                # データ形式の検証と処理
                # ケース1: 配列形式 [{"title": ..., "content": ...}, ...]
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and "title" in item and "content" in item:
                            background_data.append({
                                "title": item["title"],
                                "content": item["content"]
                            })
                        else:
                            print(f"警告: {json_file}の配列要素の形式が不正です（titleとcontentが必要）")

                # ケース2: 単一オブジェクト形式 {"title": ..., "content": ...}
                elif isinstance(data, dict) and "title" in data and "content" in data:
                    background_data.append({
                        "title": data["title"],
                        "content": data["content"]
                    })

                else:
                    print(f"警告: {json_file}の形式が不正です（titleとcontentを持つオブジェクトまたは配列が必要）")

        return {
            "background_data": background_data,
            "logs": [f"{len(background_data)}件の背景データを読み込みました"]
        }

    except Exception as e:
        return {
            "errors": [f"背景データ読み込みエラー: {str(e)}"],
            "logs": ["背景データの読み込みに失敗しました"]
        }


def check_latex_node(state: PipelineState) -> Dict[str, Any]:
    """
    LaTeX依存関係をチェックするノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    latex_available, available_tools = check_latex_dependencies()

    log_message = f"LaTeX環境チェック: {', '.join(available_tools) if available_tools else 'なし'}"

    if not latex_available:
        log_message += " (一部のツールが利用できません)"

    return {
        "latex_available": latex_available,
        "logs": [log_message]
    }


def validate_setup_node(state: PipelineState) -> Dict[str, Any]:
    """
    初期設定の検証を行うノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    errors = []

    # 背景データの確認
    if not state.get("background_data"):
        errors.append("背景データが読み込まれていません")

    # 環境変数の確認
    if not os.getenv("OPENAI_API_KEY"):
        errors.append("OPENAI_API_KEYが設定されていません")

    if not os.getenv("TAVILY_API_KEY"):
        errors.append("TAVILY_API_KEYが設定されていません")

    if errors:
        return {
            "errors": errors,
            "logs": ["初期設定の検証に失敗しました"]
        }

    return {
        "logs": ["初期設定の検証が完了しました"]
    }
