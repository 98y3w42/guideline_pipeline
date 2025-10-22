"""
国内法令・先行事例分析チェックフェーズのノード実装

新しいフロー:
1. 国内法令チェック
   - 法令検索用キーワード10個生成
   - 法令API Version 2で取得
   - テーマごとに法令権限範囲チェック→テーマ修正
2. 先行事例チェック
   - 先行事例ごとに英語クエリ10個生成
   - Tavily APIで取得
   - 先行事例とテーマの関連性判定→テーマ更新or削除
"""

import json
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage

from state import PipelineState, GuidelineTheme
from prompts import (
    LAW_SEARCH_KEYWORDS_PROMPT,
    LAW_AUTHORITY_CHECK_FOR_THEME_PROMPT,
    THEME_MODIFICATION_BASED_ON_LAW_PROMPT,
    PRECEDENT_SEARCH_QUERIES_PROMPT,
    PRECEDENT_RELEVANCE_CHECK_PROMPT,
    THEME_UPDATE_WITH_PRECEDENT_PROMPT
)
from utils import LawAPIClient, TavilySearchClient


# ===== 国内法令チェック =====

def generate_law_keywords_node(state: PipelineState) -> Dict[str, Any]:
    """
    テーマに関連する法令検索用キーワードを10個生成するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.5)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["法令キーワード生成をスキップしました"]
            }

        theme = selected_theme["refined_theme"]

        # キーワード生成プロンプト
        prompt = LAW_SEARCH_KEYWORDS_PROMPT.format(theme=theme)
        response = llm.invoke([HumanMessage(content=prompt)])
        response_text = response.content.strip()

        # JSON抽出
        if "```json" in response_text:
            json_start = response_text.find("```json") + 7
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.find("```") + 3
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        keywords = json.loads(response_text)

        return {
            "law_keywords": keywords,
            "logs": [f"{len(keywords)}個の法令検索キーワードを生成しました"]
        }

    except Exception as e:
        return {
            "errors": [f"法令キーワード生成エラー: {str(e)}"],
            "logs": ["法令キーワード生成に失敗しました"]
        }


def search_laws_node(state: PipelineState) -> Dict[str, Any]:
    """
    法令APIを用いて関連法令を検索・取得するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    try:
        law_client = LawAPIClient()
        keywords = state.get("law_keywords", [])

        if not keywords:
            return {
                "errors": ["法令検索キーワードがありません"],
                "logs": ["法令検索をスキップしました"]
            }

        # 法令を一括検索（各キーワードにつき2件まで）
        laws = law_client.batch_search_laws(keywords, limit_per_keyword=2)

        return {
            "laws": laws,
            "logs": [f"{len(laws)}件の関連法令を取得しました"]
        }

    except Exception as e:
        return {
            "errors": [f"法令検索エラー: {str(e)}"],
            "logs": ["法令検索に失敗しました"]
        }


def check_law_authority_for_theme_node(state: PipelineState) -> Dict[str, Any]:
    """
    テーマが法令権限範囲の限界を逸脱していないかチェックするノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["法令権限チェックをスキップしました"]
            }

        theme = selected_theme["refined_theme"]
        laws = state.get("laws", [])

        # 法令サマリーを作成
        laws_summary = ""
        for law in laws[:5]:  # 上位5件の法令のみ使用
            laws_summary += f"- {law.get('law_title', '不明')}（{law.get('law_num', '')}）\n"
            content = law.get('law_content', '')
            if content:
                laws_summary += f"  内容抜粋: {content[:200]}...\n"

        if not laws_summary:
            laws_summary = "関連法令が見つかりませんでした"

        # 法令権限範囲チェックプロンプト
        prompt = LAW_AUTHORITY_CHECK_FOR_THEME_PROMPT.format(
            theme=theme,
            laws_summary=laws_summary
        )

        response = llm.invoke([HumanMessage(content=prompt)])
        response_text = response.content.strip()

        # JSON抽出
        if "```json" in response_text:
            json_start = response_text.find("```json") + 7
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.find("```") + 3
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        authority_check = json.loads(response_text)

        has_issues = authority_check.get("has_authority_issues", False)
        severity = authority_check.get("severity", "none")
        issues = authority_check.get("issues", [])

        log_msg = f"法令権限チェック完了: "
        if has_issues:
            log_msg += f"{severity}レベルの問題が{len(issues)}件検出されました"
        else:
            log_msg += "問題なし"

        return {
            "law_authority_check": authority_check,
            "logs": [log_msg]
        }

    except Exception as e:
        return {
            "errors": [f"法令権限チェックエラー: {str(e)}"],
            "logs": ["法令権限チェックに失敗しました"]
        }


def modify_theme_based_on_law_node(state: PipelineState) -> Dict[str, Any]:
    """
    法令権限チェックの指摘に基づいてテーマを修正するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.5)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["テーマ修正をスキップしました"]
            }

        authority_check = state.get("law_authority_check", {})
        has_issues = authority_check.get("has_authority_issues", False)

        # 問題がない場合は修正不要
        if not has_issues:
            return {
                "logs": ["法令権限に問題がないため、テーマ修正は不要です"]
            }

        # 問題がある場合、テーマを修正
        original_theme = selected_theme["refined_theme"]
        issues = authority_check.get("issues", [])

        # 指摘内容をテキスト化
        issues_text = ""
        for i, issue in enumerate(issues, 1):
            issues_text += f"{i}. [{issue.get('issue_type', '不明')}]\n"
            issues_text += f"   問題: {issue.get('description', '')}\n"
            issues_text += f"   法的懸念: {issue.get('legal_basis_concern', '')}\n"
            issues_text += f"   推奨: {issue.get('recommendation', '')}\n\n"

        # テーマ修正プロンプト
        prompt = THEME_MODIFICATION_BASED_ON_LAW_PROMPT.format(
            original_theme=original_theme,
            law_check_issues=issues_text
        )

        response = llm.invoke([HumanMessage(content=prompt)])
        modified_theme = response.content.strip()

        # selected_themeを更新
        updated_theme = selected_theme.copy()
        updated_theme["refined_theme"] = modified_theme

        return {
            "selected_theme": updated_theme,
            "logs": [f"法令権限チェックの指摘に基づき、テーマを修正しました（{len(issues)}件の問題に対応）"]
        }

    except Exception as e:
        return {
            "errors": [f"テーマ修正エラー: {str(e)}"],
            "logs": ["テーマ修正に失敗しました"]
        }


# ===== 先行事例チェック =====

def generate_precedent_queries_node(state: PipelineState) -> Dict[str, Any]:
    """
    先行事例検索用の英語クエリを10個生成するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.5)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません - 先行事例クエリ生成をスキップします"],
                "logs": ["先行事例クエリ生成に失敗しました"]
            }

        theme = selected_theme["refined_theme"]

        # 英語クエリ生成プロンプト
        prompt = PRECEDENT_SEARCH_QUERIES_PROMPT.format(theme=theme)
        response = llm.invoke([HumanMessage(content=prompt)])
        response_text = response.content.strip()

        # JSON抽出
        if "```json" in response_text:
            json_start = response_text.find("```json") + 7
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.find("```") + 3
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        queries = json.loads(response_text)

        return {
            "precedent_queries": queries,
            "logs": [f"{len(queries)}個の先行事例検索クエリ（英語）を生成しました"]
        }

    except Exception as e:
        return {
            "errors": [f"先行事例クエリ生成エラー: {str(e)}"],
            "logs": ["先行事例クエリ生成に失敗しました"]
        }


def search_precedents_node(state: PipelineState) -> Dict[str, Any]:
    """
    Tavily APIを用いて国際的な先行事例を検索するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    try:
        tavily_client = TavilySearchClient()
        queries = state.get("precedent_queries", [])

        if not queries:
            return {
                "errors": ["先行事例検索クエリがありません"],
                "logs": ["先行事例検索をスキップしました"]
            }

        # 各クエリで検索（クエリあたり2件まで）
        all_precedents = []
        for query in queries:
            results = tavily_client.search(query, max_results=2)
            all_precedents.extend(results)

        # 重複を除去（URLベース）
        unique_precedents = []
        seen_urls = set()
        for precedent in all_precedents:
            url = precedent.get("url", "")
            if url and url not in seen_urls:
                unique_precedents.append(precedent)
                seen_urls.add(url)

        return {
            "precedents": unique_precedents,
            "logs": [f"{len(unique_precedents)}件の先行事例を取得しました"]
        }

    except Exception as e:
        return {
            "errors": [f"先行事例検索エラー: {str(e)}"],
            "logs": ["先行事例検索に失敗しました"]
        }


def check_precedent_relevance_node(state: PipelineState) -> Dict[str, Any]:
    """
    取得した先行事例がテーマと関連するか判定するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["先行事例関連性チェックをスキップしました"]
            }

        theme = selected_theme["refined_theme"]
        precedents = state.get("precedents", [])

        if not precedents:
            return {
                "errors": ["先行事例が取得されていません"],
                "logs": ["先行事例関連性チェックをスキップしました"]
            }

        relevant_precedents = []

        # 各先行事例について関連性をチェック（上位10件まで）
        for precedent in precedents[:10]:
            precedent_summary = f"タイトル: {precedent.get('title', '不明')}\n"
            precedent_summary += f"内容: {precedent.get('content', '')[:300]}...\n"
            precedent_summary += f"URL: {precedent.get('url', '')}"

            # 関連性チェックプロンプト
            prompt = PRECEDENT_RELEVANCE_CHECK_PROMPT.format(
                theme=theme,
                precedent_summary=precedent_summary
            )

            response = llm.invoke([HumanMessage(content=prompt)])
            response_text = response.content.strip()

            # JSON抽出
            if "```json" in response_text:
                json_start = response_text.find("```json") + 7
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()
            elif "```" in response_text:
                json_start = response_text.find("```") + 3
                json_end = response_text.find("```", json_start)
                response_text = response_text[json_start:json_end].strip()

            try:
                relevance = json.loads(response_text)

                # 関連性がある場合のみ保存
                if relevance.get("is_relevant", False):
                    relevant_precedents.append({
                        "precedent": precedent,
                        "relevance_level": relevance.get("relevance_level", "medium"),
                        "explanation": relevance.get("explanation", ""),
                        "key_insights": relevance.get("key_insights", "")
                    })
            except json.JSONDecodeError:
                print(f"先行事例の関連性チェックでJSON解析エラー: {precedent.get('title', '不明')}")
                continue

        return {
            "relevant_precedents": relevant_precedents,
            "logs": [f"{len(precedents)}件中{len(relevant_precedents)}件の関連する先行事例を特定しました"]
        }

    except Exception as e:
        return {
            "errors": [f"先行事例関連性チェックエラー: {str(e)}"],
            "logs": ["先行事例関連性チェックに失敗しました"]
        }


def update_or_delete_theme_node(state: PipelineState) -> Dict[str, Any]:
    """
    先行事例の関連性に基づいて、テーマを更新または削除するノード
    - 関連する先行事例がある場合: テーマ説明に先行事例を言及
    - 関連する先行事例がない場合: テーマを削除（selected_themeをNoneに）

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.5)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["テーマ更新をスキップしました"]
            }

        relevant_precedents = state.get("relevant_precedents", [])

        # 関連する先行事例がない場合、テーマを削除
        if not relevant_precedents:
            return {
                "selected_theme": None,
                "logs": ["関連する先行事例が見つからなかったため、テーマを削除しました"],
                "errors": ["テーマが削除されました - 先行事例との関連性なし"]
            }

        # 関連する先行事例がある場合、テーマに先行事例を言及
        original_theme = selected_theme["refined_theme"]

        # 先行事例情報をテキスト化（上位3件まで）
        precedents_text = ""
        for i, rel_prec in enumerate(relevant_precedents[:3], 1):
            precedent = rel_prec["precedent"]
            precedents_text += f"{i}. {precedent.get('title', '不明')}\n"
            precedents_text += f"   関連性: {rel_prec['relevance_level']} - {rel_prec['explanation']}\n"
            precedents_text += f"   示唆: {rel_prec['key_insights']}\n"
            precedents_text += f"   出典: {precedent.get('url', '')}\n\n"

        # テーマ更新プロンプト
        prompt = THEME_UPDATE_WITH_PRECEDENT_PROMPT.format(
            original_theme=original_theme,
            relevant_precedents=precedents_text
        )

        response = llm.invoke([HumanMessage(content=prompt)])
        updated_theme_description = response.content.strip()

        # selected_themeを更新
        updated_theme = selected_theme.copy()
        updated_theme["refined_theme"] = updated_theme_description

        return {
            "selected_theme": updated_theme,
            "logs": [f"テーマに{len(relevant_precedents)}件の先行事例情報を追加しました"]
        }

    except Exception as e:
        return {
            "errors": [f"テーマ更新エラー: {str(e)}"],
            "logs": ["テーマ更新に失敗しました"]
        }
