"""
シミュレーション分析フェーズのノード実装
"""

import json
from typing import Dict, Any
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage

from state import (
    PipelineState,
    RIAResult,
    StakeholderImpact,
    CaseStudyResult,
    SimulationAnalysis
)
from prompts import (
    RIA_ANALYSIS_PROMPT,
    STAKEHOLDER_ANALYSIS_BASE_PROMPT,
    STAKEHOLDER_SCENARIOS,
    STAKEHOLDER_SYNTHESIS_PROMPT,
    CASE_STUDY_GENERATION_PROMPT,
    CASE_STUDY_SIMULATION_PROMPT,
    THEME_REFINEMENT_BASED_ON_SIMULATION_PROMPT
)


def ria_analysis_node(state: PipelineState) -> Dict[str, Any]:
    """
    RIA（規制影響分析）を実施するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)

    try:
        # デバッグ: RIA分析開始時のrefine状態を確認
        refine_history = state.get("refine_history", [])
        current_iteration_from_history = len(refine_history)
        print(f"\n{'='*80}")
        print(f"[RIA分析開始] リファイン回数: {current_iteration_from_history}回")
        print(f"[RIA分析開始] refine_history件数: {len(refine_history)}")
        if refine_history:
            print(f"[RIA分析開始] 前回のリファイン理由: {refine_history[-1].get('reason', 'N/A')[:80]}...")
        print(f"{'='*80}")

        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません - RIA分析をスキップします"],
                "logs": ["RIA分析に失敗しました"]
            }

        theme = selected_theme["refined_theme"]

        # 法令と先行事例のサマリーを作成
        laws_summary = "\n".join([
            f"- {law['law_title']}: {law['relevance']}"
            for law in state.get("law_references", [])[:5]
        ]) or "関連法令なし"

        precedents_summary = "\n".join([
            f"- {case['title']}: {case['summary'][:100]}"
            for case in state.get("precedent_cases", [])[:5]
        ]) or "先行事例なし"

        prompt = RIA_ANALYSIS_PROMPT.format(
            theme=theme,
            laws_summary=laws_summary,
            precedents_summary=precedents_summary
        )

        response = llm.invoke([HumanMessage(content=prompt)])
        response_text = response.content.strip()

        # JSON抽出
        original_response = response_text  # デバッグ用に元のレスポンスを保存
        if "```json" in response_text:
            json_start = response_text.find("```json") + 7
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.find("```") + 3
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        # JSONパース試行
        try:
            ria_data = json.loads(response_text)
        except json.JSONDecodeError as json_err:
            print(f"\n[RIA JSON Parse Error]")
            print(f"エラー詳細: {json_err}")
            print(f"エラー位置: 行{json_err.lineno}, 列{json_err.colno}")
            print(f"\n=== LLMの生の出力（最初の500文字） ===")
            print(original_response[:500])
            print(f"\n=== 抽出されたJSON（最初の500文字） ===")
            print(response_text[:500])
            raise  # エラーを再送出して外側のexceptでキャッチ

        ria_result: RIAResult = {
            "target_institutions": ria_data.get("target_institutions", ""),
            "compliance_cost": ria_data.get("compliance_cost", ""),
            "system_modification": ria_data.get("system_modification", ""),
            "organizational_impact": ria_data.get("organizational_impact", ""),
            "market_competition": ria_data.get("market_competition", ""),
            "is_feasible": ria_data.get("is_feasible", True),
            "concerns": ria_data.get("concerns", [])
        }

        return {
            "_ria_result": ria_result,
            "logs": ["RIA分析が完了しました"]
        }

    except Exception as e:
        return {
            "errors": [f"RIA分析エラー: {str(e)}"],
            "logs": ["RIA分析に失敗しました"]
        }


def stakeholder_analysis_node(state: PipelineState) -> Dict[str, Any]:
    """
    ステークホルダー別影響分析を実施するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    # デバッグログ
    refine_history = state.get("refine_history", [])
    print(f"\n[ステークホルダー分析開始] リファイン回数: {len(refine_history)}回")

    llm = ChatOpenAI(model=state["model_name"], temperature=0.5)

    selected_theme = state.get("selected_theme")
    if not selected_theme:
        return {
            "errors": ["選択されたテーマがありません - ステークホルダー分析をスキップします"],
            "logs": ["ステークホルダー分析に失敗しました"]
        }

    theme = selected_theme["refined_theme"]

    stakeholder_analyses = {}

    try:
        # 各ステークホルダーの分析を実行
        for key, scenario in STAKEHOLDER_SCENARIOS.items():
            prompt = STAKEHOLDER_ANALYSIS_BASE_PROMPT.format(
                stakeholder_type=scenario["type"],
                theme=theme,
                stakeholder_description=scenario["description"],
                analysis_points=scenario["points"]
            )

            response = llm.invoke([HumanMessage(content=prompt)])
            stakeholder_analyses[key] = response.content.strip()

        # 統合分析
        synthesis_prompt = STAKEHOLDER_SYNTHESIS_PROMPT.format(
            theme=theme,
            major_banks_analysis=stakeholder_analyses.get("major_banks", ""),
            regional_banks_analysis=stakeholder_analyses.get("regional_banks", ""),
            fintech_analysis=stakeholder_analyses.get("fintech", ""),
            consumers_analysis=stakeholder_analyses.get("consumers", "")
        )

        synthesis_response = llm.invoke([HumanMessage(content=synthesis_prompt)])
        synthesis_text = synthesis_response.content.strip()

        # JSON抽出
        original_synthesis = synthesis_text  # デバッグ用
        if "```json" in synthesis_text:
            json_start = synthesis_text.find("```json") + 7
            json_end = synthesis_text.find("```", json_start)
            synthesis_text = synthesis_text[json_start:json_end].strip()
        elif "```" in synthesis_text:
            json_start = synthesis_text.find("```") + 3
            json_end = synthesis_text.find("```", json_start)
            synthesis_text = synthesis_text[json_start:json_end].strip()

        try:
            synthesis_data = json.loads(synthesis_text)
        except json.JSONDecodeError as json_err:
            print(f"\n[Stakeholder Synthesis JSON Parse Error]")
            print(f"エラー詳細: {json_err}")
            print(f"エラー位置: 行{json_err.lineno}, 列{json_err.colno}")
            print(f"\n=== LLMの生の出力（最初の500文字） ===")
            print(original_synthesis[:500])
            print(f"\n=== 抽出されたJSON（最初の500文字） ===")
            print(synthesis_text[:500])
            raise

        stakeholder_result: StakeholderImpact = {
            "major_banks": stakeholder_analyses.get("major_banks", ""),
            "regional_banks": stakeholder_analyses.get("regional_banks", ""),
            "fintech": stakeholder_analyses.get("fintech", ""),
            "consumers": stakeholder_analyses.get("consumers", ""),
            "is_feasible": synthesis_data.get("is_feasible", True),
            "concerns": synthesis_data.get("concerns", [])
        }

        return {
            "_stakeholder_result": stakeholder_result,
            "logs": ["ステークホルダー別影響分析が完了しました"]
        }

    except Exception as e:
        return {
            "errors": [f"ステークホルダー分析エラー: {str(e)}"],
            "logs": ["ステークホルダー分析に失敗しました"]
        }


def case_study_generation_node(state: PipelineState) -> Dict[str, Any]:
    """
    ケーススタディの事例を生成するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    # デバッグログ
    refine_history = state.get("refine_history", [])
    print(f"\n[ケーススタディ生成開始] リファイン回数: {len(refine_history)}回")

    llm = ChatOpenAI(model=state["model_name"], temperature=0.7)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません - ケーススタディ生成をスキップします"],
                "logs": ["ケーススタディ生成に失敗しました"]
            }

        theme = selected_theme["refined_theme"]
        prompt = CASE_STUDY_GENERATION_PROMPT.format(theme=theme)

        response = llm.invoke([HumanMessage(content=prompt)])
        response_text = response.content.strip()

        # JSON抽出
        original_case_response = response_text  # デバッグ用
        if "```json" in response_text:
            json_start = response_text.find("```json") + 7
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.find("```") + 3
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        try:
            case_examples = json.loads(response_text)
        except json.JSONDecodeError as json_err:
            print(f"\n[Case Study JSON Parse Error]")
            print(f"エラー詳細: {json_err}")
            print(f"エラー位置: 行{json_err.lineno}, 列{json_err.colno}")
            print(f"\n=== LLMの生の出力（最初の500文字） ===")
            print(original_case_response[:500])
            print(f"\n=== 抽出されたJSON（最初の500文字） ===")
            print(response_text[:500])
            raise

        return {
            "_case_examples": case_examples,
            "logs": [f"{len(case_examples)}件のケーススタディ事例を生成しました"]
        }

    except Exception as e:
        return {
            "errors": [f"ケーススタディ生成エラー: {str(e)}"],
            "logs": ["ケーススタディ生成に失敗しました"]
        }


def case_study_simulation_node(state: PipelineState) -> Dict[str, Any]:
    """
    ケーススタディのシミュレーションを実施するノード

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
                "errors": ["選択されたテーマがありません - ケーススタディシミュレーションをスキップします"],
                "logs": ["ケーススタディシミュレーションに失敗しました"]
            }

        theme = selected_theme["refined_theme"]
        case_examples = state.get("_case_examples", [])

        # 事例を文字列に整形
        cases_text = json.dumps(case_examples, ensure_ascii=False, indent=2)

        prompt = CASE_STUDY_SIMULATION_PROMPT.format(
            theme=theme,
            case_examples=cases_text
        )

        response = llm.invoke([HumanMessage(content=prompt)])
        response_text = response.content.strip()

        # JSON抽出
        original_simulation_response = response_text  # デバッグ用
        if "```json" in response_text:
            json_start = response_text.find("```json") + 7
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()
        elif "```" in response_text:
            json_start = response_text.find("```") + 3
            json_end = response_text.find("```", json_start)
            response_text = response_text[json_start:json_end].strip()

        try:
            simulation_data = json.loads(response_text)
        except json.JSONDecodeError as json_err:
            print(f"\n[Case Study Simulation JSON Parse Error]")
            print(f"エラー詳細: {json_err}")
            print(f"エラー位置: 行{json_err.lineno}, 列{json_err.colno}")
            print(f"\n=== LLMの生の出力（最初の500文字） ===")
            print(original_simulation_response[:500])
            print(f"\n=== 抽出されたJSON（最初の500文字） ===")
            print(response_text[:500])

            # JSON修復を試みる
            print("\n[JSON修復を試みます...]")
            import re

            # edge_casesフィールドのみを対象に修復
            # パターン: "edge_cases": ["case_id": "X", "case_id": "Y"] → "edge_cases": ["X", "Y"]

            # edge_casesフィールド全体を抽出
            edge_cases_match = re.search(r'"edge_cases"\s*:\s*\[(.*?)\]', response_text, re.DOTALL)

            if edge_cases_match:
                edge_cases_content = edge_cases_match.group(1)
                print(f"[DEBUG] 元のedge_cases内容: {edge_cases_content}")

                # "key": "value" パターンを "value" に置き換え
                # 例: "case_id": "9" → "9"
                fixed_edge_cases = re.sub(r'"[^"]+"\s*:\s*"([^"]+)"', r'"\1"', edge_cases_content)
                print(f"[DEBUG] 修復後のedge_cases内容: {fixed_edge_cases}")

                # 元のJSONのedge_cases部分を置き換え
                fixed_text = response_text.replace(edge_cases_match.group(0), f'"edge_cases": [{fixed_edge_cases}]')
            else:
                print("[WARNING] edge_casesフィールドが見つかりませんでした")
                fixed_text = response_text

            try:
                simulation_data = json.loads(fixed_text)
                print("[SUCCESS] JSON修復に成功しました")
                print(f"修復後のJSON（最初の300文字）:\n{fixed_text[:300]}")
            except json.JSONDecodeError as retry_err:
                print(f"[FAILED] JSON修復に失敗しました: {retry_err}")
                print("[INFO] デフォルト値を使用します")

                # デフォルト値を使用
                simulation_data = {
                    "edge_cases": ["JSON解析エラーのため、詳細なエッジケースを取得できませんでした"],
                    "is_feasible": False,  # 安全のためfalseとする
                    "concerns": ["ケーススタディシミュレーションのJSON解析に失敗しました"],
                    "recommendations": "プロンプトとLLMレスポンスの形式を確認してください"
                }

        case_study_result: CaseStudyResult = {
            "case_examples": [case.get("scenario", "") for case in case_examples],
            "edge_cases": simulation_data.get("edge_cases", []),
            "is_feasible": simulation_data.get("is_feasible", True),
            "concerns": simulation_data.get("concerns", [])
        }

        return {
            "_case_study_result": case_study_result,
            "logs": ["ケーススタディシミュレーションが完了しました"]
        }

    except Exception as e:
        return {
            "errors": [f"ケーススタディシミュレーションエラー: {str(e)}"],
            "logs": ["ケーススタディシミュレーションに失敗しました"]
        }


def synthesis_simulation_node(state: PipelineState) -> Dict[str, Any]:
    """
    シミュレーション分析結果を統合するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    try:
        ria_result = state.get("_ria_result")
        stakeholder_result = state.get("_stakeholder_result")
        case_study_result = state.get("_case_study_result")

        if not all([ria_result, stakeholder_result, case_study_result]):
            return {
                "errors": ["シミュレーション分析結果が不完全です"],
                "logs": ["シミュレーション統合に失敗しました"]
            }

        # 総合的な実施可能性を判定
        overall_feasibility = (
            ria_result["is_feasible"] and
            stakeholder_result["is_feasible"] and
            case_study_result["is_feasible"]
        )

        # 全ての留意点を統合
        all_concerns = (
            ria_result["concerns"] +
            stakeholder_result["concerns"] +
            case_study_result["concerns"]
        )

        simulation_analysis: SimulationAnalysis = {
            "ria": ria_result,
            "stakeholder": stakeholder_result,
            "case_study": case_study_result,
            "overall_feasibility": overall_feasibility,
            "all_concerns": all_concerns
        }

        # selected_themeも更新
        selected_theme = state.get("selected_theme")
        if selected_theme:
            updated_theme = selected_theme.copy()
            updated_theme["is_feasible"] = overall_feasibility
            updated_theme["concerns"] = all_concerns
        else:
            updated_theme = None

        # 現在のリファイン回数をログに含める（refine_historyの長さから計算）
        refine_history = state.get("refine_history", [])
        current_iteration = len(refine_history)

        print(f"\n{'='*80}")
        print(f"[シミュレーション統合] リファイン回数: {current_iteration}回")
        print(f"[シミュレーション統合] 総合実施可能性: {overall_feasibility}")
        print(f"[シミュレーション統合] 懸念事項数: {len(all_concerns)}件")
        print(f"{'='*80}")

        log_msg = f"シミュレーション分析が完了しました（リファイン回数: {current_iteration}回）"
        if not overall_feasibility:
            log_msg += f" - ガイドライン策定不可と判定（懸念事項{len(all_concerns)}件）"
        else:
            log_msg += " - ガイドライン策定可能と判定"

        # IMPORTANT: refine_iterationをrefine_historyの長さで再計算して明示的に設定
        return {
            "simulation_analysis": simulation_analysis,
            "selected_theme": updated_theme,
            "refine_iteration": current_iteration,  # refine_historyの長さで再設定
            "logs": [log_msg]
        }

    except Exception as e:
        return {
            "errors": [f"シミュレーション統合エラー: {str(e)}"],
            "logs": ["シミュレーション統合に失敗しました"]
        }


def refine_theme_based_on_simulation_node(state: PipelineState) -> Dict[str, Any]:
    """
    シミュレーション分析の結果に基づいてテーマをリファインするノード
    is_feasibleがfalseの場合に呼ばれる

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.6)

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["テーマリファインをスキップしました"]
            }

        simulation_analysis = state.get("simulation_analysis")
        if not simulation_analysis:
            return {
                "errors": ["シミュレーション分析結果がありません"],
                "logs": ["テーマリファインをスキップしました"]
            }

        # リファイン回数を履歴の長さから計算（より確実）
        refine_history = state.get("refine_history", [])
        current_iteration = len(refine_history)  # 履歴の長さ = これまでのリファイン回数
        refine_iteration = current_iteration + 1  # 次のリファイン回数

        # リファイン開始ログ
        print(f"\n{'='*80}")
        print(f"[テーマリファイン開始]")
        print(f"  現在のリファイン回数: {current_iteration}回")
        print(f"  次のリファイン回数: {refine_iteration}回")
        print(f"  refine_history長さ: {len(refine_history)}")
        print(f"{'='*80}")

        # シミュレーション分析結果のサマリーを作成
        ria = simulation_analysis.get("ria", {})
        stakeholder = simulation_analysis.get("stakeholder", {})
        case_study = simulation_analysis.get("case_study", {})

        # 文字列化してからスライス（Noneや辞書型対策）
        target_inst = str(ria.get('target_institutions', '不明'))[:100]
        compliance_cost = str(ria.get('compliance_cost', '不明'))[:100]

        simulation_summary = f"""
RIA分析:
  - 実施可能性: {'可' if ria.get('is_feasible') else '不可'}
  - 対象機関: {target_inst}...
  - コスト: {compliance_cost}...

ステークホルダー分析:
  - 実施可能性: {'可' if stakeholder.get('is_feasible') else '不可'}

ケーススタディ分析:
  - 実施可能性: {'可' if case_study.get('is_feasible') else '不可'}
  - エッジケース数: {len(case_study.get('edge_cases', []))}件
"""

        # 全ての懸念事項を統合
        all_concerns = simulation_analysis.get("all_concerns", [])
        concerns_text = "\n".join([f"- {concern}" for concern in all_concerns[:10]])  # 上位10件

        # リファイン履歴を整形
        refine_history_text = ""
        for i, history in enumerate(state.get("refine_history", []), 1):
            refine_history_text += f"\n【リファイン{i}回目】\n"
            refine_history_text += f"理由: {history.get('reason', '不明')}\n"
            # improvementを文字列化してからスライス
            improvement = str(history.get('improvement', '不明'))
            refine_history_text += f"改善内容: {improvement[:100]}...\n"

        if not refine_history_text:
            refine_history_text = "初回のリファイン"

        # リファインプロンプト
        prompt = THEME_REFINEMENT_BASED_ON_SIMULATION_PROMPT.format(
            original_theme=selected_theme["refined_theme"],
            simulation_summary=simulation_summary,
            concerns=concerns_text,
            refine_history=refine_history_text
        )

        response = llm.invoke([HumanMessage(content=prompt)])
        refined_theme_description = response.content.strip()

        # リファイン履歴に記録
        refine_record = {
            "iteration": refine_iteration,
            "reason": f"シミュレーション分析でis_feasible=false（懸念事項{len(all_concerns)}件）",
            "improvement": refined_theme_description,
            "concerns": all_concerns[:5]  # 上位5件の懸念事項
        }

        # selected_themeを更新
        updated_theme = selected_theme.copy()
        updated_theme["refined_theme"] = refined_theme_description
        updated_theme["is_feasible"] = True  # リファイン後は一旦feasibleとして再評価
        updated_theme["concerns"] = []  # 懸念事項をクリア

        # 履歴全体を更新（明示的な全体更新）
        updated_refine_history = refine_history + [refine_record]

        # 詳細デバッグログ
        print(f"\n{'='*80}")
        print(f"[テーマリファイン完了]")
        print(f"  リファイン回数: {len(refine_history)} → {refine_iteration}回")
        print(f"  refine_history長さ: {len(refine_history)} → {len(updated_refine_history)}")
        print(f"  リファイン理由: {str(refine_record['reason'])[:80]}...")
        print(f"  リファイン後テーマ（100文字）: {str(refined_theme_description)[:100]}...")
        print(f"{'='*80}")

        return {
            "selected_theme": updated_theme,
            "refine_iteration": refine_iteration,  # 明示的に設定
            "refine_history": updated_refine_history,  # 履歴全体を新しいリストで置き換え
            # 一時データをクリアして再評価を強制
            "_ria_result": None,
            "_stakeholder_result": None,
            "_case_study_result": None,
            "_case_examples": None,
            "simulation_analysis": None,
            "logs": [f"テーマをリファインしました（{refine_iteration}回目）: 次のループで再評価します"]
        }

    except Exception as e:
        return {
            "errors": [f"テーマリファインエラー: {str(e)}"],
            "logs": ["テーマリファインに失敗しました"]
        }


def prepare_simulation_rerun_node(state: PipelineState) -> Dict[str, Any]:
    """
    リファイン後、シミュレーション再実行の準備をするノード
    このノードはrefineノードとRIA分析ノードの間に挟むことで、
    refine_historyの更新を確実に伝播させる

    Args:
        state: パイプラインの状態

    Returns:
        状態の確認ログと、refine_iterationの再計算
    """
    refine_history = state.get("refine_history", [])
    current_iteration = len(refine_history)

    print(f"\n{'='*80}")
    print(f"[シミュレーション再実行準備]")
    print(f"  refine_history長さ: {len(refine_history)}")
    print(f"  計算されたリファイン回数: {current_iteration}回")
    if refine_history:
        last_refine = refine_history[-1]
        print(f"  最後のリファイン理由: {last_refine.get('reason', 'N/A')[:80]}...")
    print(f"  これから{current_iteration}回目のリファイン後のシミュレーション分析を実行します")
    print(f"{'='*80}")

    # refine_iterationを再計算して明示的に返す
    # これにより、次のノード（RIA分析）で正しい値が参照される
    return {
        "refine_iteration": current_iteration,
        "logs": [f"シミュレーション再実行準備完了（リファイン{current_iteration}回後）"]
    }
