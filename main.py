#!/usr/bin/env python3
"""
金融庁ガイドライン生成パイプライン - メインエントリーポイント

使用方法:
    python main.py --background ./background_data --model gpt-4o --num-ideas 3
"""

import argparse
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from state import create_initial_state
from graph import create_guideline_graph


def parse_arguments():
    """コマンドライン引数をパースする"""
    parser = argparse.ArgumentParser(
        description="金融庁ガイドライン生成パイプライン",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
例:
    python main.py --background ./background_data --model gpt-4o --num-ideas 3

環境変数:
    OPENAI_API_KEY: OpenAI APIキー（必須）
    TAVILY_API_KEY: Tavily APIキー（必須）
        """
    )

    parser.add_argument(
        "--background",
        type=str,
        default="./background_data",
        help="背景データディレクトリのパス（デフォルト: ./background_data）"
    )

    parser.add_argument(
        "--model",
        type=str,
        default="gpt-4o-mini",
        help="使用するLLMモデル（デフォルト: gpt-4o）"
    )

    parser.add_argument(
        "--num-ideas",
        type=int,
        default=3,
        help="生成するアイデア数（デフォルト: 3）"
    )

    return parser.parse_args()


def validate_environment():
    """環境変数を検証する"""
    required_vars = ["OPENAI_API_KEY", "TAVILY_API_KEY"]
    missing_vars = []

    for var in required_vars:
        if not os.getenv(var):
            missing_vars.append(var)

    if missing_vars:
        print("エラー: 以下の環境変数が設定されていません:")
        for var in missing_vars:
            print(f"  - {var}")
        print("\n.envファイルを作成するか、環境変数を設定してください。")
        sys.exit(1)


def print_banner():
    """バナーを表示する"""
    print("=" * 80)
    print("金融庁ガイドライン生成パイプライン".center(80))
    print("Financial Services Agency Guideline Generation Pipeline".center(80))
    print("=" * 80)
    print()


def print_phase_header(phase_name: str):
    """フェーズヘッダーを表示する"""
    print("\n" + "=" * 80)
    print(f"  {phase_name}")
    print("=" * 80)


def main():
    """メイン実行関数"""
    # .envファイルを読み込み
    load_dotenv()

    # バナー表示
    print_banner()

    # 引数のパース
    args = parse_arguments()

    print(f"設定:")
    print(f"  背景データディレクトリ: {args.background}")
    print(f"  使用モデル: {args.model}")
    print(f"  生成アイデア数: {args.num_ideas}")
    print()

    # 環境変数の検証
    validate_environment()
    print("✓ 環境変数の検証が完了しました")

    # 背景データディレクトリの確認
    background_path = Path(args.background)
    if not background_path.exists():
        print(f"\nエラー: 背景データディレクトリが見つかりません: {args.background}")
        print("ディレクトリを作成し、背景データのJSONファイルを配置してください。")
        sys.exit(1)

    print(f"✓ 背景データディレクトリを確認しました: {args.background}")

    # 初期状態の作成
    initial_state = create_initial_state(
        model_name=args.model,
        num_ideas=args.num_ideas,
        background_dir=args.background
    )

    print("\n初期状態を作成しました")

    # グラフの作成
    print("\nパイプラインを構築中...")
    graph = create_guideline_graph()
    print("✓ パイプラインの構築が完了しました")

    # パイプラインの実行
    print_phase_header("パイプライン実行開始")

    try:
        # グラフを実行（recursion_limitを設定）
        final_state = graph.invoke(
            initial_state,
            {"recursion_limit": 100}  # デフォルト25から100に増加
        )

        # 実行結果の表示
        print_phase_header("実行結果")

        # エラーの表示
        if final_state.get("errors"):
            print("\n⚠ 以下のエラーが発生しました:")
            for error in final_state["errors"]:
                print(f"  - {error}")

        # ログの表示
        if final_state.get("logs"):
            print("\n📋 実行ログ:")
            for log in final_state["logs"][-10:]:  # 最後の10件
                print(f"  {log}")

        # 最終成果物の確認
        if final_state.get("final_pdf_path"):
            print(f"\n✅ ガイドラインPDFを生成しました:")
            print(f"   {final_state['final_pdf_path']}")

            # レビュー結果の表示
            review_result = final_state.get("review_result")
            if review_result:
                print(f"\n📊 レビュー結果:")
                print(f"   法令権限チェック: {len(review_result.get('law_check_issues', []))}件の指摘")
                print(f"   平易性チェック: {len(review_result.get('clarity_issues', []))}件の指摘")
                print(f"   パブリックコメント: {len(review_result.get('public_comments', []))}件")
                print(f"   修正適用: {len(review_result.get('modifications', []))}件")
        else:
            print("\n⚠ ガイドラインの生成が完了しませんでした")

            # シミュレーション分析の結果を確認
            sim_analysis = final_state.get("simulation_analysis")
            if sim_analysis and not sim_analysis.get("overall_feasibility"):
                print("\nガイドライン策定不可の理由:")
                for concern in sim_analysis.get("all_concerns", [])[:5]:
                    print(f"  - {concern}")

        # テーマ情報の表示
        selected_theme = final_state.get("selected_theme")
        if selected_theme:
            print(f"\n📌 選択されたテーマ:")
            print(f"   {selected_theme.get('title')}")

        print("\n" + "=" * 80)
        print("パイプライン実行完了".center(80))
        print("=" * 80)

    except KeyboardInterrupt:
        print("\n\n中断されました")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nエラーが発生しました: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
