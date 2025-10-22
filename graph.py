"""
金融庁ガイドライン生成パイプライン - LangGraphグラフ定義

このモジュールは、パイプライン全体のグラフ構造を定義します。
"""

from typing import Literal
from langgraph.graph import StateGraph, END

from state import PipelineState
from nodes import (
    # Setup nodes
    load_background_data_node,
    check_latex_node,
    validate_setup_node,
    # Theme nodes
    generate_themes_node,
    refine_themes_node,
    save_themes_node,
    select_theme_node,
    # Analysis nodes (Phase 3)
    generate_law_keywords_node,
    search_laws_node,
    check_law_authority_for_theme_node,
    modify_theme_based_on_law_node,
    generate_precedent_queries_node,
    search_precedents_node,
    check_precedent_relevance_node,
    update_or_delete_theme_node,
    # Simulation nodes
    ria_analysis_node,
    stakeholder_analysis_node,
    case_study_generation_node,
    case_study_simulation_node,
    synthesis_simulation_node,
    refine_theme_based_on_simulation_node,
    prepare_simulation_rerun_node,
    # Writing nodes
    download_guideline_example_node,
    generate_chapter_structure_node,
    write_chapters_node,
    review_chapters_node,
    search_references_node,
    revise_chapters_node,
    check_latex_errors_node,
    compile_pdf_node,
    # Review nodes
    law_authority_check_node,
    clarity_check_node,
    fix_law_clarity_issues_node,
    generate_public_comments_node,
    respond_to_comments_node,
    apply_public_comment_modifications_node,
    final_latex_check_node,
    compile_final_pdf_node
)


def should_continue_after_simulation(state: PipelineState) -> Literal["continue", "refine", "end"]:
    """
    シミュレーション分析の結果に基づいて継続するか判定する

    Args:
        state: パイプラインの状態

    Returns:
        "continue" (次のフェーズへ) / "refine" (テーマをリファインして再試行) / "end" (終了)
    """
    simulation_analysis = state.get("simulation_analysis")

    if not simulation_analysis:
        return "end"

    # 総合的な実施可能性をチェック
    if not simulation_analysis.get("overall_feasibility", False):
        # リファイン回数をチェック（refine_historyの長さで判定 - より確実）
        refine_history = state.get("refine_history", [])
        current_iteration = len(refine_history)  # 履歴の長さ = 実行済みリファイン回数
        max_iterations = state.get("max_refine_iterations", 5)

        # デバッグ: 現在のリファイン回数を確認
        print(f"\n[DEBUG] 現在のリファイン回数: {current_iteration} (refine_history長さ), max: {max_iterations}")
        print(f"[DEBUG] refine_iteration値: {state.get('refine_iteration', 0)}")

        if current_iteration < max_iterations:
            # まだリファイン可能
            next_iteration = current_iteration + 1
            print(f"\n注意: シミュレーション分析でis_feasible=falseと判定されました（{next_iteration}/{max_iterations}回目のリファイン）")
            print("理由:")
            for concern in simulation_analysis.get("all_concerns", [])[:5]:
                print(f"  - {concern}")
            print("\nテーマをリファインして再試行します...")
            return "refine"
        else:
            # 最大リファイン回数に達した
            print(f"\n警告: {max_iterations}回のリファイン後もシミュレーション分析でis_feasible=falseです。")
            print("理由:")
            for concern in simulation_analysis.get("all_concerns", [])[:5]:
                print(f"  - {concern}")
            print("\nパイプラインを終了します。")
            return "end"

    return "continue"


def create_guideline_graph() -> StateGraph:
    """
    金融庁ガイドライン生成パイプラインのグラフを作成する

    Returns:
        コンパイル済みのStateGraph
    """
    # グラフの初期化
    workflow = StateGraph(PipelineState)

    # ========================================
    # フェーズ1: 初期設定
    # ========================================
    workflow.add_node("load_background_data", load_background_data_node)
    workflow.add_node("check_latex", check_latex_node)
    workflow.add_node("validate_setup", validate_setup_node)

    # ========================================
    # フェーズ2: テーマ生成
    # ========================================
    workflow.add_node("generate_themes", generate_themes_node)
    workflow.add_node("refine_themes", refine_themes_node)
    workflow.add_node("save_themes", save_themes_node)
    workflow.add_node("select_theme", select_theme_node)

    # ========================================
    # フェーズ3: 法令・先行事例分析チェック
    # ========================================
    # 国内法令チェック
    workflow.add_node("generate_law_keywords", generate_law_keywords_node)
    workflow.add_node("search_laws", search_laws_node)
    workflow.add_node("check_law_authority_for_theme", check_law_authority_for_theme_node)
    workflow.add_node("modify_theme_based_on_law", modify_theme_based_on_law_node)

    # 先行事例チェック
    workflow.add_node("generate_precedent_queries", generate_precedent_queries_node)
    workflow.add_node("search_precedents", search_precedents_node)
    workflow.add_node("check_precedent_relevance", check_precedent_relevance_node)
    workflow.add_node("update_or_delete_theme", update_or_delete_theme_node)

    # ========================================
    # フェーズ4: シミュレーション分析（逐次実行 + リファインループ）
    # ========================================
    workflow.add_node("ria_analysis", ria_analysis_node)
    workflow.add_node("stakeholder_analysis", stakeholder_analysis_node)
    workflow.add_node("case_study_generation", case_study_generation_node)
    workflow.add_node("case_study_simulation", case_study_simulation_node)
    workflow.add_node("synthesis_simulation", synthesis_simulation_node)
    workflow.add_node("refine_theme_based_on_simulation", refine_theme_based_on_simulation_node)
    workflow.add_node("prepare_simulation_rerun", prepare_simulation_rerun_node)

    # ========================================
    # フェーズ5: ガイドライン執筆
    # ========================================
    workflow.add_node("download_guideline_example", download_guideline_example_node)
    workflow.add_node("generate_chapter_structure", generate_chapter_structure_node)
    workflow.add_node("write_chapters", write_chapters_node)
    workflow.add_node("review_chapters", review_chapters_node)
    workflow.add_node("search_references", search_references_node)
    workflow.add_node("revise_chapters", revise_chapters_node)
    workflow.add_node("check_latex_errors", check_latex_errors_node)
    workflow.add_node("compile_pdf", compile_pdf_node)

    # ========================================
    # フェーズ6: レビュー
    # ========================================
    workflow.add_node("law_authority_check", law_authority_check_node)
    workflow.add_node("clarity_check", clarity_check_node)
    workflow.add_node("fix_law_clarity_issues", fix_law_clarity_issues_node)
    workflow.add_node("generate_public_comments", generate_public_comments_node)
    workflow.add_node("respond_to_comments", respond_to_comments_node)
    workflow.add_node("apply_public_comment_modifications", apply_public_comment_modifications_node)
    workflow.add_node("final_latex_check", final_latex_check_node)
    workflow.add_node("compile_final_pdf", compile_final_pdf_node)

    # ========================================
    # エッジ定義
    # ========================================

    # エントリーポイント
    workflow.set_entry_point("load_background_data")

    # フェーズ1: 初期設定（並列実行可能）
    workflow.add_edge("load_background_data", "check_latex")
    workflow.add_edge("check_latex", "validate_setup")

    # フェーズ2: テーマ生成
    workflow.add_edge("validate_setup", "generate_themes")
    workflow.add_edge("generate_themes", "refine_themes")
    workflow.add_edge("refine_themes", "save_themes")
    workflow.add_edge("save_themes", "select_theme")

    # フェーズ3: 法令・先行事例分析チェック（新フロー）
    # 国内法令チェック: キーワード生成→検索→権限チェック→テーマ修正
    workflow.add_edge("select_theme", "generate_law_keywords")
    workflow.add_edge("generate_law_keywords", "search_laws")
    workflow.add_edge("search_laws", "check_law_authority_for_theme")
    workflow.add_edge("check_law_authority_for_theme", "modify_theme_based_on_law")

    # 先行事例チェック: クエリ生成→検索→関連性チェック→テーマ更新or削除
    workflow.add_edge("modify_theme_based_on_law", "generate_precedent_queries")
    workflow.add_edge("generate_precedent_queries", "search_precedents")
    workflow.add_edge("search_precedents", "check_precedent_relevance")
    workflow.add_edge("check_precedent_relevance", "update_or_delete_theme")

    # フェーズ4: シミュレーション分析（逐次実行に変更 - リファイン履歴の正確な蓄積のため）
    # Phase 3完了後、RIA分析から順次実行
    workflow.add_edge("update_or_delete_theme", "ria_analysis")
    workflow.add_edge("ria_analysis", "stakeholder_analysis")
    workflow.add_edge("stakeholder_analysis", "case_study_generation")
    workflow.add_edge("case_study_generation", "case_study_simulation")

    # 全てのシミュレーション分析を統合（逐次実行なので case_study_simulation から直接）
    workflow.add_edge("case_study_simulation", "synthesis_simulation")

    # シミュレーション後の条件分岐（ループ構造）
    workflow.add_conditional_edges(
        "synthesis_simulation",
        should_continue_after_simulation,
        {
            "continue": "download_guideline_example",  # is_feasible=true → 次のフェーズへ
            "refine": "refine_theme_based_on_simulation",  # is_feasible=false → リファイン
            "end": END  # 最大リファイン回数に達した → 終了
        }
    )

    # リファイン後、Phase 4のシミュレーション分析を再実行（逐次実行）
    # prepare_simulation_rerunノードを経由してrefine_historyの更新を確実に伝播
    workflow.add_edge("refine_theme_based_on_simulation", "prepare_simulation_rerun")
    workflow.add_edge("prepare_simulation_rerun", "ria_analysis")

    # フェーズ5: ガイドライン執筆
    workflow.add_edge("download_guideline_example", "generate_chapter_structure")
    workflow.add_edge("generate_chapter_structure", "write_chapters")
    workflow.add_edge("write_chapters", "review_chapters")
    workflow.add_edge("review_chapters", "search_references")
    workflow.add_edge("search_references", "revise_chapters")
    workflow.add_edge("revise_chapters", "check_latex_errors")
    workflow.add_edge("check_latex_errors", "compile_pdf")

    # フェーズ6: レビュー
    # ステップ1: 法令チェックと平易性チェック（並列実行）
    workflow.add_edge("compile_pdf", "law_authority_check")
    workflow.add_edge("compile_pdf", "clarity_check")

    # 法令チェックと平易性チェックの修正（chaptersを更新）
    workflow.add_edge("law_authority_check", "fix_law_clarity_issues")
    workflow.add_edge("clarity_check", "fix_law_clarity_issues")

    # ステップ2: パブリックコメント処理（fix_law_clarity_issues完了後）
    workflow.add_edge("fix_law_clarity_issues", "generate_public_comments")
    workflow.add_edge("generate_public_comments", "respond_to_comments")
    workflow.add_edge("respond_to_comments", "apply_public_comment_modifications")

    # ステップ3: 最終チェック（apply_public_comment_modifications完了後）
    workflow.add_edge("apply_public_comment_modifications", "final_latex_check")

    # 最終PDF生成
    workflow.add_edge("final_latex_check", "compile_final_pdf")
    workflow.add_edge("compile_final_pdf", END)

    # グラフのコンパイル
    return workflow.compile()


def create_graph():
    """グラフを作成するエイリアス関数"""
    return create_guideline_graph()
