"""
ガイドラインテーマ生成フェーズのノード実装
"""

import json
import uuid
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage

from state import PipelineState, GuidelineTheme
from prompts import THEME_GENERATION_PROMPT, THEME_REFINEMENT_PROMPT


def generate_themes_node(state: PipelineState) -> Dict[str, Any]:
    """
    すべての背景データに基づいてガイドラインテーマをnum_ideas個生成するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.1)
    all_themes: List[GuidelineTheme] = []

    try:
        # すべての背景データを統合
        background_text = ""
        for i, bg_data in enumerate(state["background_data"], 1):
            background_text += f"\n【背景データ{i}】\n"
            background_text += f"タイトル: {bg_data['title']}\n"
            background_text += f"内容: {bg_data['content']}\n"

        # すべての背景データを元にnum_ideas個のテーマを生成
        prompt = THEME_GENERATION_PROMPT.format(
            num_ideas=state["num_ideas"],
            title="総合的な背景データ",
            content=background_text
        )

        response = llm.invoke([HumanMessage(content=prompt)])
        response_text = response.content

        # JSON部分を抽出
        try:
            # マークダウンのコードブロックを除去
            if "```json" in response_text:
                json_start = response_text.find("```json") + 7
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()
            elif "```" in response_text:
                json_start = response_text.find("```") + 3
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()

            themes_data = json.loads(response_text)

            # GuidelineTheme形式に変換
            for theme_data in themes_data:
                theme: GuidelineTheme = {
                    "theme_id": str(uuid.uuid4()),
                    "title": theme_data.get("theme_title", ""),
                    "background_data": state["background_data"][0],  # 代表として最初の背景データを参照
                    "refined_theme": theme_data.get("theme_description", ""),
                    "is_feasible": True,
                    "concerns": []
                }
                all_themes.append(theme)

        except json.JSONDecodeError as e:
            print(f"テーマ生成のJSON解析エラー: {e}")
            print(f"レスポンス: {response_text}")
            return {
                "errors": [f"JSON解析エラー: {str(e)}"],
                "logs": ["テーマ生成に失敗しました"]
            }

        return {
            "themes": all_themes,
            "logs": [f"{len(all_themes)}個のテーマを生成しました（全背景データを統合）"]
        }

    except Exception as e:
        return {
            "errors": [f"テーマ生成エラー: {str(e)}"],
            "logs": ["テーマ生成に失敗しました"]
        }


def refine_themes_node(state: PipelineState) -> Dict[str, Any]:
    """
    生成されたテーマを改善するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.5)
    refined_themes = []

    try:
        for theme in state["themes"]:
            # テーマ改善プロンプト
            prompt = THEME_REFINEMENT_PROMPT.format(
                theme=theme["refined_theme"],
                background=theme["background_data"]["content"]
            )

            response = llm.invoke([HumanMessage(content=prompt)])
            refined_description = response.content.strip()

            # テーマを更新
            refined_theme = theme.copy()
            refined_theme["refined_theme"] = refined_description
            refined_themes.append(refined_theme)

        return {
            "themes": refined_themes,
            "logs": [f"{len(refined_themes)}個のテーマを改善しました"]
        }

    except Exception as e:
        return {
            "errors": [f"テーマ改善エラー: {str(e)}"],
            "logs": ["テーマ改善に失敗しました"]
        }


def save_themes_node(state: PipelineState) -> Dict[str, Any]:
    """
    テーマをJSONファイルに保存するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    try:
        import os

        # results/ディレクトリに保存
        results_dir = "./results"
        os.makedirs(results_dir, exist_ok=True)
        output_path = f"{results_dir}/themes.json"

        # 保存用にシリアライズ
        themes_data = []
        for theme in state["themes"]:
            themes_data.append({
                "theme_id": theme["theme_id"],
                "title": theme["title"],
                "background_title": theme["background_data"]["title"],
                "refined_theme": theme["refined_theme"],
                "is_feasible": theme["is_feasible"],
                "concerns": theme["concerns"]
            })

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(themes_data, f, ensure_ascii=False, indent=2)

        return {
            "logs": [f"テーマを保存しました: {output_path}"]
        }

    except Exception as e:
        return {
            "errors": [f"テーマ保存エラー: {str(e)}"],
            "logs": ["テーマ保存に失敗しました"]
        }


def select_theme_node(state: PipelineState) -> Dict[str, Any]:
    """
    最初のテーマを選択するノード（実際の運用では、ユーザーが選択する）

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    themes = state.get("themes", [])

    if not themes:
        return {
            "selected_theme": None,
            "errors": ["選択可能なテーマがありません"],
            "logs": ["テーマ選択に失敗しました - テーマが生成されていません"]
        }

    # 最初のテーマを選択（実際の運用では対話的に選択）
    selected_theme = themes[0]

    return {
        "selected_theme": selected_theme,
        "logs": [f"テーマを選択しました: {selected_theme.get('title', '(タイトルなし)')}"]
    }
