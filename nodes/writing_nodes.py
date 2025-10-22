"""
ガイドライン執筆フェーズのノード実装
"""

import json
import os
import requests
from typing import Dict, Any, List
from pathlib import Path
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage

from state import PipelineState, Chapter
from utils import TavilySearchClient, check_latex_syntax
from prompts import (
    CHAPTER_STRUCTURE_PROMPT,
    CHAPTER_WRITING_BASE_PROMPT,
    CHAPTER_REVIEW_PROMPT,
    CHAPTER_REVISION_PROMPT,
    LATEX_ERROR_FIX_PROMPT
)


def download_guideline_example_node(state: PipelineState) -> Dict[str, Any]:
    """
    参考となるガイドライン例をダウンロードするノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    url = "https://www.fsa.go.jp/news/r6/sonota/20241004/18.pdf"
    output_dir = Path("./results/references")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "guideline_example.pdf"

    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()

        with open(output_path, 'wb') as f:
            f.write(response.content)

        return {
            "guideline_example_path": str(output_path),
            "logs": [f"ガイドライン例をダウンロードしました: {output_path}"]
        }

    except Exception as e:
        # エラーでもパイプラインを継続
        return {
            "guideline_example_path": None,
            "logs": [f"ガイドライン例のダウンロードに失敗しました: {str(e)}"]
        }


def generate_chapter_structure_node(state: PipelineState) -> Dict[str, Any]:
    """
    ガイドラインの章構成を生成するノード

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
                "logs": ["テーマが選択されていません"]
            }
        
        theme = selected_theme["refined_theme"]

        # サマリー作成
        laws_summary = ", ".join([
            law["law_title"] for law in state.get("law_references", [])[:3]
        ]) or "なし"

        sim_analysis = state.get("simulation_analysis")
        ria_summary = "実施済み" if sim_analysis else "未実施"
        stakeholder_summary = "実施済み" if sim_analysis else "未実施"

        prompt = CHAPTER_STRUCTURE_PROMPT.format(
            theme=theme,
            laws_summary=laws_summary,
            ria_summary=ria_summary,
            stakeholder_summary=stakeholder_summary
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

        chapter_structure = json.loads(response_text)

        return {
            "chapter_structure": chapter_structure,
            "logs": [f"{len(chapter_structure)}章の構成を生成しました"]
        }

    except Exception as e:
        return {
            "errors": [f"章構成生成エラー: {str(e)}"],
            "logs": ["章構成生成に失敗しました"]
        }


def write_chapters_node(state: PipelineState) -> Dict[str, Any]:
    """
    各章を順次執筆するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.6)
    chapters: List[Chapter] = []

    try:
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["テーマが選択されていません"]
            }

        theme = selected_theme["refined_theme"]
        chapter_structure = state.get("chapter_structure", [])

        if not chapter_structure:
            return {
                "errors": ["章構成が生成されていません"],
                "logs": ["章構成が空です"]
            }

        print(f"\n[DEBUG] 章構成: {len(chapter_structure)}章")

        # 関連情報の準備
        law_refs = state.get("law_references", [])[:3]
        concerns = state.get("selected_theme", {}).get("concerns", [])[:5]

        law_info = chr(10).join([f"- {law.get('law_title', '不明')}: {str(law.get('relevance', ''))}" for law in law_refs]) if law_refs else "なし"
        concerns_info = chr(10).join([f"- {str(concern)}" for concern in concerns]) if concerns else "なし"

        context_info = f"""
【関連法令】
{law_info}

【留意点】
{concerns_info}
"""

        # ガイドライン例の情報
        guideline_example = "（ガイドライン例は参考資料として別途参照してください）"

        # 各章を順次執筆
        for i, chapter_title in enumerate(chapter_structure, start=1):
            print(f"\n[INFO] 第{i}章「{chapter_title}」を執筆中...")

            # これまでに執筆された章の要約
            previous_chapters = ""
            if chapters:
                previous_chapters = "\n\n".join([
                    f"【第{ch['chapter_num']}章: {ch['title']}】\n{ch['content'][:200]}..."
                    for ch in chapters[-2:]  # 直前の2章のみ
                ])

            try:
                prompt = CHAPTER_WRITING_BASE_PROMPT.format(
                    theme=theme,
                    chapter_structure="\n".join([f"{j}. {title}" for j, title in enumerate(chapter_structure, 1)]),
                    chapter_num=i,
                    chapter_title=chapter_title,
                    previous_chapters=previous_chapters or "（最初の章です）",
                    context_info=context_info,
                    guideline_example=guideline_example
                )
            except KeyError as e:
                return {
                    "errors": [f"プロンプトフォーマットエラー（第{i}章）: 未定義のキー '{e.args[0]}'"],
                    "logs": [f"第{i}章のプロンプト生成に失敗しました"]
                }

            response = llm.invoke([HumanMessage(content=prompt)])
            chapter_content = response.content.strip()

            if not chapter_content:
                print(f"[WARNING] 第{i}章のコンテンツが空です")
                return {
                    "errors": [f"第{i}章の生成に失敗しました（空のレスポンス）"],
                    "logs": [f"第{i}章のLLMレスポンスが空でした"]
                }

            # LaTeXコードブロックを除去
            original_content = chapter_content
            if "```latex" in chapter_content:
                latex_start = chapter_content.find("```latex") + 8
                latex_end = chapter_content.find("```", latex_start)
                if latex_end > latex_start:
                    chapter_content = chapter_content[latex_start:latex_end].strip()
            elif "```" in chapter_content:
                latex_start = chapter_content.find("```") + 3
                latex_end = chapter_content.find("```", latex_start)
                if latex_end > latex_start:
                    chapter_content = chapter_content[latex_start:latex_end].strip()

            # コードブロック除去後にコンテンツが空になった場合
            if not chapter_content:
                print(f"[WARNING] 第{i}章のコンテンツ抽出後が空です。元のコンテンツを使用します。")
                chapter_content = original_content

            # 基本的なLaTeX構文チェック
            if not ("\\subsection" in chapter_content or "\\par" in chapter_content or "\\begin" in chapter_content):
                print(f"[WARNING] 第{i}章にLaTeX構文が見つかりません")

            chapter: Chapter = {
                "chapter_num": i,
                "title": chapter_title,
                "content": chapter_content,
                "review_notes": [],
                "references": []
            }
            chapters.append(chapter)
            print(f"[INFO] 第{i}章を執筆完了（{len(chapter_content)}文字）")

        return {
            "chapters": chapters,
            "logs": [f"{len(chapters)}章を執筆しました"]
        }

    except KeyError as e:
        return {
            "errors": [f"章執筆エラー: 未定義のキー '{e.args[0]}'"],
            "logs": ["章執筆に失敗しました（プロンプトフォーマットエラー）"]
        }
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[ERROR] 章執筆エラー詳細:\n{error_detail}")
        return {
            "errors": [f"章執筆エラー: {str(e)}"],
            "logs": ["章執筆に失敗しました"]
        }


def review_chapters_node(state: PipelineState) -> Dict[str, Any]:
    """
    各章をレビューするノード（参照分類を含む）

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)
    reviewed_chapters = []

    try:
        # 章構成を取得
        chapter_structure = state.get("chapter_structure", [])
        chapter_structure_text = "\n".join([
            f"第{i}章: {title}"
            for i, title in enumerate(chapter_structure, 1)
        ])

        print(f"\n[INFO] {len(state.get('chapters', []))}章のレビューを開始...")

        for chapter in state.get("chapters", []):
            chapter_num = chapter.get("chapter_num", 0)
            print(f"[INFO] 第{chapter_num}章をレビュー中...")

            prompt = CHAPTER_REVIEW_PROMPT.format(
                chapter_content=chapter["content"],
                chapter_structure=chapter_structure_text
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
                review_data = json.loads(response_text)
            except json.JSONDecodeError as e:
                print(f"[WARNING] 第{chapter_num}章のレビューJSON解析エラー: {e}")
                print(f"[DEBUG] レスポンス（最初の300文字）: {response_text[:300]}")
                review_data = {
                    "chapter_references": [],
                    "law_references": [],
                    "literature_references": [],
                    "corrections": []
                }

            # 参照要求の統計を表示
            chapter_refs = len(review_data.get("chapter_references", []))
            law_refs = len(review_data.get("law_references", []))
            lit_refs = len(review_data.get("literature_references", []))
            corrections = len(review_data.get("corrections", []))

            print(f"[INFO] 第{chapter_num}章: 他章参照{chapter_refs}件, 法令参照{law_refs}件, 文献参照{lit_refs}件, 修正{corrections}件")

            # レビュー結果を章に追加
            reviewed_chapter = chapter.copy()
            reviewed_chapter["_review_data"] = review_data
            reviewed_chapters.append(reviewed_chapter)

        return {
            "chapters": reviewed_chapters,
            "logs": [f"{len(reviewed_chapters)}章のレビューが完了しました"]
        }

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[ERROR] 章レビューエラー詳細:\n{error_detail}")
        return {
            "errors": [f"章レビューエラー: {str(e)}"],
            "logs": ["章レビューに失敗しました"]
        }


def search_references_node(state: PipelineState) -> Dict[str, Any]:
    """
    参照を検索して検証するノード
    - 他の章参照: 章構成から適切な参照先を特定
    - 法令参照: 法令APIで検索して関連性を検証
    - 文献参照: Tavilyで検索して関連性を検証

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    from prompts import (
        FIND_CHAPTER_REFERENCE_PROMPT,
        GENERATE_LAW_SEARCH_QUERIES_PROMPT,
        VERIFY_LAW_REFERENCE_PROMPT,
        GENERATE_LITERATURE_SEARCH_QUERIES_PROMPT,
        VERIFY_LITERATURE_REFERENCE_PROMPT
    )
    from utils import LawAPIClient

    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)
    chapters_with_refs = []

    try:
        tavily_client = TavilySearchClient()
        law_client = LawAPIClient()

        chapters = state.get("chapters", [])
        print(f"\n[INFO] 参照検索を開始: {len(chapters)}章を処理")

        for chapter in chapters:
            chapter_num = chapter.get("chapter_num", 0)
            review_data = chapter.get("_review_data", {})

            print(f"\n[INFO] 第{chapter_num}章の参照を検索中...")

            # 他の章の要約を作成（自分自身の章を除外）
            chapters_summary = "\n\n".join([
                f"【第{ch['chapter_num']}章: {ch['title']}】\n{ch['content'][:300]}..."
                for ch in chapters
                if ch.get('chapter_num') != chapter_num  # 自分自身の章を除外
            ])

            if not chapters_summary:
                print(f"[INFO] 第{chapter_num}章: 参照可能な他の章がありません")
                chapters_summary = "（他の章はありません）"

            # 検証済み参照を格納
            verified_chapter_refs = []
            verified_law_refs = []
            verified_lit_refs = []

            # ==================== 1. 他の章参照の検索 ====================
            chapter_refs = review_data.get("chapter_references", [])
            print(f"[INFO] 他の章参照: {len(chapter_refs)}件を処理")

            for ref in chapter_refs:
                try:
                    prompt = FIND_CHAPTER_REFERENCE_PROMPT.format(
                        location=ref.get("location", ""),
                        reason=ref.get("reason", ""),
                        expected_content=ref.get("expected_content", ""),
                        chapters_summary=chapters_summary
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

                    result = json.loads(response_text)

                    if result.get("found", False):
                        verified_chapter_refs.append({
                            "location": ref.get("location", ""),
                            "reference": f"第{result.get('chapter_num', '?')}章「{result.get('section_title', '')}」参照"
                        })
                        print(f"  ✓ 他章参照見つかりました: 第{result.get('chapter_num', '?')}章")
                    else:
                        print(f"  ✗ 他章参照見つからず: {ref.get('location', '')[:30]}...")
                except Exception as e:
                    print(f"  ✗ 他章参照検索エラー: {e}")

            # ==================== 2. 法令参照の検索 ====================
            law_refs = review_data.get("law_references", [])
            print(f"[INFO] 法令参照: {len(law_refs)}件を処理")

            for idx, ref in enumerate(law_refs, 1):
                try:
                    print(f"\n  [法令参照 {idx}/{len(law_refs)}]")
                    print(f"    箇所: {ref.get('location', '')[:50]}...")
                    print(f"    理由: {ref.get('reason', '')[:50]}...")
                    print(f"    期待される法令: {ref.get('expected_law', '')[:50]}...")

                    # ステップ1: クエリ生成
                    print(f"    ステップ1: 検索クエリを生成中...")
                    query_prompt = GENERATE_LAW_SEARCH_QUERIES_PROMPT.format(
                        location=ref.get("location", ""),
                        reason=ref.get("reason", ""),
                        expected_law=ref.get("expected_law", "")
                    )

                    response = llm.invoke([HumanMessage(content=query_prompt)])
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
                    print(f"    → 生成されたクエリ: {queries}")

                    # ステップ2: 法令検索（各クエリを順次実行）
                    found_relevant_law = False
                    for query_idx, query in enumerate(queries, 1):
                        print(f"    ステップ2-{query_idx}: 法令検索中 (クエリ: '{query}')...")

                        # 法令検索を実行（必ず完了してから次へ）
                        # search_and_get_full_text() を使用して本文も取得
                        laws = law_client.search_and_get_full_text(query, limit=3)
                        print(f"    → 検索結果: {len(laws)}件の法令が見つかりました")

                        if not laws:
                            print(f"    → このクエリでは法令が見つかりませんでした")
                            continue

                        # ステップ3: 各法令の関連性を検証（順次実行）
                        for law_idx, law in enumerate(laws, 1):
                            print(f"    ステップ3-{query_idx}-{law_idx}: 法令の関連性を検証中...")
                            print(f"      法令名: {law.get('law_title', '不明')}")
                            print(f"      法令番号: {law.get('law_num', '不明')}")

                            # 関連性検証
                            verify_prompt = VERIFY_LAW_REFERENCE_PROMPT.format(
                                location=ref.get("location", ""),
                                reason=ref.get("reason", ""),
                                expected_law=ref.get("expected_law", ""),
                                law_title=law.get("law_title", ""),
                                law_num=law.get("law_num", ""),
                                law_content=str(law.get("content", ""))[:500]
                            )

                            verify_response = llm.invoke([HumanMessage(content=verify_prompt)])
                            verify_text = verify_response.content.strip()

                            # JSON抽出
                            if "```json" in verify_text:
                                json_start = verify_text.find("```json") + 7
                                json_end = verify_text.find("```", json_start)
                                verify_text = verify_text[json_start:json_end].strip()
                            elif "```" in verify_text:
                                json_start = verify_text.find("```") + 3
                                json_end = verify_text.find("```", json_start)
                                verify_text = verify_text[json_start:json_end].strip()

                            verify_result = json.loads(verify_text)

                            is_relevant = verify_result.get("is_relevant", False)
                            print(f"      → 関連性: {'あり' if is_relevant else 'なし'}")

                            if is_relevant:
                                ref_text = verify_result.get("reference_text", "")
                                verified_law_refs.append({
                                    "location": ref.get("location", ""),
                                    "reference": ref_text
                                })
                                print(f"    ✓ 法令参照が確定しました: {ref_text[:80]}...")
                                found_relevant_law = True
                                break  # 関連法令が見つかったので、このクエリの検索を終了

                        if found_relevant_law:
                            break  # 関連法令が見つかったので、次のクエリは試さない

                    if not found_relevant_law:
                        print(f"    ✗ 関連する法令が見つかりませんでした（全{len(queries)}クエリを試行）")

                except Exception as e:
                    print(f"    ✗ 法令参照検索エラー: {e}")
                    import traceback
                    traceback.print_exc()

            # ==================== 3. 文献参照の検索 ====================
            lit_refs = review_data.get("literature_references", [])
            print(f"[INFO] 文献参照: {len(lit_refs)}件を処理")

            for idx, ref in enumerate(lit_refs, 1):
                try:
                    print(f"\n  [文献参照 {idx}/{len(lit_refs)}]")
                    print(f"    箇所: {ref.get('location', '')[:50]}...")
                    print(f"    理由: {ref.get('reason', '')[:50]}...")
                    print(f"    トピック: {ref.get('topic', '')[:50]}...")

                    # ステップ1: クエリ生成
                    print(f"    ステップ1: 検索クエリを生成中...")
                    query_prompt = GENERATE_LITERATURE_SEARCH_QUERIES_PROMPT.format(
                        location=ref.get("location", ""),
                        reason=ref.get("reason", ""),
                        topic=ref.get("topic", "")
                    )

                    response = llm.invoke([HumanMessage(content=query_prompt)])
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
                    print(f"    → 生成されたクエリ: {queries[:5]}")  # 最初の5件を表示

                    # ステップ2: 文献検索（各クエリを順次実行）
                    found_relevant_lit = False
                    for query_idx, query in enumerate(queries[:5], 1):  # 最初の5件のみ
                        print(f"    ステップ2-{query_idx}: 文献検索中 (クエリ: '{query}')...")

                        # 文献検索を実行（必ず完了してから次へ）
                        results = tavily_client.search(query, max_results=3)
                        print(f"    → 検索結果: {len(results)}件の文献が見つかりました")

                        if not results:
                            print(f"    → このクエリでは文献が見つかりませんでした")
                            continue

                        # ステップ3: 各文献の関連性を検証（順次実行）
                        for result_idx, result in enumerate(results, 1):
                            print(f"    ステップ3-{query_idx}-{result_idx}: 文献の関連性を検証中...")
                            print(f"      タイトル: {result.get('title', '不明')[:60]}...")
                            print(f"      URL: {result.get('url', '不明')[:60]}...")

                            # 関連性検証
                            verify_prompt = VERIFY_LITERATURE_REFERENCE_PROMPT.format(
                                location=ref.get("location", ""),
                                reason=ref.get("reason", ""),
                                topic=ref.get("topic", ""),
                                title=result.get("title", ""),
                                url=result.get("url", ""),
                                summary=result.get("content", "")[:300]
                            )

                            verify_response = llm.invoke([HumanMessage(content=verify_prompt)])
                            verify_text = verify_response.content.strip()

                            # JSON抽出
                            if "```json" in verify_text:
                                json_start = verify_text.find("```json") + 7
                                json_end = verify_text.find("```", json_start)
                                verify_text = verify_text[json_start:json_end].strip()
                            elif "```" in verify_text:
                                json_start = verify_text.find("```") + 3
                                json_end = verify_text.find("```", json_start)
                                verify_text = verify_text[json_start:json_end].strip()

                            verify_result = json.loads(verify_text)

                            is_relevant = verify_result.get("is_relevant", False)
                            print(f"      → 関連性: {'あり' if is_relevant else 'なし'}")

                            if is_relevant:
                                ref_text = verify_result.get("reference_text", "")
                                verified_lit_refs.append({
                                    "location": ref.get("location", ""),
                                    "reference": ref_text
                                })
                                print(f"    ✓ 文献参照が確定しました: {ref_text[:80]}...")
                                found_relevant_lit = True
                                break  # 関連文献が見つかったので、このクエリの検索を終了

                        if found_relevant_lit:
                            break  # 関連文献が見つかったので、次のクエリは試さない

                    if not found_relevant_lit:
                        print(f"    ✗ 関連する文献が見つかりませんでした（全{min(len(queries), 5)}クエリを試行）")

                except Exception as e:
                    print(f"    ✗ 文献参照検索エラー: {e}")
                    import traceback
                    traceback.print_exc()

            # 検証済み参照を章に追加
            chapter_with_refs = chapter.copy()
            chapter_with_refs["_verified_chapter_refs"] = verified_chapter_refs
            chapter_with_refs["_verified_law_refs"] = verified_law_refs
            chapter_with_refs["_verified_lit_refs"] = verified_lit_refs

            total_verified = len(verified_chapter_refs) + len(verified_law_refs) + len(verified_lit_refs)
            print(f"[INFO] 第{chapter_num}章: 検証済み参照 {total_verified}件")

            chapters_with_refs.append(chapter_with_refs)

        return {
            "chapters": chapters_with_refs,
            "logs": ["参照検索が完了しました"]
        }

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[ERROR] 参照検索エラー詳細:\n{error_detail}")
        return {
            "errors": [f"参照検索エラー: {str(e)}"],
            "logs": ["参照検索に失敗しました"]
        }


def revise_chapters_node(state: PipelineState) -> Dict[str, Any]:
    """
    レビュー結果と検証済み参照に基づいて章を修正するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)
    revised_chapters = []

    try:
        print(f"\n[INFO] {len(state.get('chapters', []))}章の修正を開始...")

        for chapter in state.get("chapters", []):
            chapter_num = chapter.get("chapter_num", 0)
            review_data = chapter.get("_review_data", {})

            # 修正が必要な箇所
            corrections = review_data.get("corrections", [])

            # 検証済み参照を取得
            verified_chapter_refs = chapter.get("_verified_chapter_refs", [])
            verified_law_refs = chapter.get("_verified_law_refs", [])
            verified_lit_refs = chapter.get("_verified_lit_refs", [])

            # 全ての検証済み参照を注釈として統合
            annotations = []

            # 他の章参照
            for ref in verified_chapter_refs:
                annotations.append({
                    "location": ref["location"],
                    "note": ref["reference"]
                })

            # 法令参照
            for ref in verified_law_refs:
                annotations.append({
                    "location": ref["location"],
                    "note": ref["reference"]
                })

            # 文献参照
            for ref in verified_lit_refs:
                annotations.append({
                    "location": ref["location"],
                    "note": ref["reference"]
                })

            # 修正が必要な場合のみ修正
            if corrections or annotations:
                print(f"[INFO] 第{chapter_num}章を修正中: 修正{len(corrections)}件, 参照{len(annotations)}件")

                prompt = CHAPTER_REVISION_PROMPT.format(
                    original_chapter=chapter["content"],
                    corrections=json.dumps(corrections, ensure_ascii=False, indent=2),
                    annotations=json.dumps(annotations, ensure_ascii=False, indent=2)
                )

                response = llm.invoke([HumanMessage(content=prompt)])
                revised_content = response.content.strip()

                # LaTeXコードブロックを除去
                original_revised = revised_content
                if "```latex" in revised_content:
                    latex_start = revised_content.find("```latex") + 8
                    latex_end = revised_content.find("```", latex_start)
                    if latex_end > latex_start:
                        revised_content = revised_content[latex_start:latex_end].strip()
                elif "```" in revised_content:
                    latex_start = revised_content.find("```") + 3
                    latex_end = revised_content.find("```", latex_start)
                    if latex_end > latex_start:
                        revised_content = revised_content[latex_start:latex_end].strip()

                if not revised_content:
                    print(f"[WARNING] 第{chapter_num}章: 修正後のコンテンツが空です。元のコンテンツを使用します。")
                    revised_content = chapter["content"]

                revised_chapter = chapter.copy()
                revised_chapter["content"] = revised_content
                revised_chapters.append(revised_chapter)
                print(f"[INFO] 第{chapter_num}章の修正完了（{len(revised_content)}文字）")
            else:
                print(f"[INFO] 第{chapter_num}章: 修正不要")
                revised_chapters.append(chapter)

        return {
            "chapters": revised_chapters,
            "logs": [f"章の修正が完了しました（{len(revised_chapters)}章）"]
        }

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[ERROR] 章修正エラー詳細:\n{error_detail}")
        return {
            "errors": [f"章修正エラー: {str(e)}"],
            "logs": ["章修正に失敗しました"]
        }


def check_latex_errors_node(state: PipelineState) -> Dict[str, Any]:
    """
    各章のLaTeX構文をチェックし、エラーがあれば修正するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.2)
    checked_chapters = []

    try:
        chapters = state.get("chapters", [])
        if not chapters:
            print("[WARNING] チェックする章がありません")
            return {
                "errors": ["チェックする章がありません"],
                "logs": ["章が空です"]
            }

        print(f"\n[INFO] {len(chapters)}章のLaTeX構文チェックを開始...")

        for chapter in chapters:
            chapter_num = chapter.get("chapter_num", 0)
            content = chapter.get("content", "")

            if not content:
                print(f"[WARNING] 第{chapter_num}章のコンテンツが空です")
                checked_chapters.append(chapter)
                continue

            print(f"[INFO] 第{chapter_num}章をチェック中...")
            max_iterations = 3
            iteration = 0

            while iteration < max_iterations:
                # LaTeX構文チェック
                is_valid, errors = check_latex_syntax(content)

                if is_valid or not errors:
                    print(f"[INFO] 第{chapter_num}章: LaTeX構文OK")
                    break

                print(f"[WARNING] 第{chapter_num}章: {len(errors)}個のLaTeX構文エラーを検出（修正試行 {iteration + 1}/{max_iterations}）")

                # エラーがある場合は修正
                prompt = LATEX_ERROR_FIX_PROMPT.format(
                    latex_content=content,
                    errors="\n".join(errors[:10])  # 最初の10個のエラー
                )

                response = llm.invoke([HumanMessage(content=prompt)])
                fixed_content = response.content.strip()

                # LaTeXコードブロックを除去
                if "```latex" in fixed_content:
                    latex_start = fixed_content.find("```latex") + 8
                    latex_end = fixed_content.find("```", latex_start)
                    if latex_end > latex_start:
                        fixed_content = fixed_content[latex_start:latex_end].strip()
                elif "```" in fixed_content:
                    latex_start = fixed_content.find("```") + 3
                    latex_end = fixed_content.find("```", latex_start)
                    if latex_end > latex_start:
                        fixed_content = fixed_content[latex_start:latex_end].strip()

                if fixed_content and fixed_content != content:
                    content = fixed_content
                    print(f"[INFO] 第{chapter_num}章: LaTeX構文を修正しました")
                else:
                    print(f"[WARNING] 第{chapter_num}章: 修正できませんでした")
                    break

                iteration += 1

            checked_chapter = chapter.copy()
            checked_chapter["content"] = content
            checked_chapters.append(checked_chapter)

        print(f"[INFO] LaTeX構文チェック完了: {len(checked_chapters)}章")

        return {
            "chapters": checked_chapters,
            "logs": [f"LaTeX構文チェックが完了しました（{len(checked_chapters)}章）"]
        }

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[ERROR] LaTeX構文チェックエラー詳細:\n{error_detail}")
        return {
            "errors": [f"LaTeX構文チェックエラー: {str(e)}"],
            "logs": ["LaTeX構文チェックに失敗しました"]
        }


def compile_pdf_node(state: PipelineState) -> Dict[str, Any]:
    """
    章を統合してPDFにコンパイルするノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    from utils import create_latex_document, compile_latex_to_pdf

    try:
        # ガイドラインタイトル
        selected_theme = state.get("selected_theme")
        if not selected_theme:
            return {
                "errors": ["選択されたテーマがありません"],
                "logs": ["テーマが選択されていません"]
            }

        title = selected_theme["title"]
        chapters = state.get("chapters", [])

        if not chapters:
            return {
                "errors": ["コンパイルする章がありません"],
                "logs": ["章が空です"]
            }

        print(f"\n[INFO] PDFコンパイル開始: {len(chapters)}章を統合")

        # 章を(タイトル, 内容)のリストに変換
        chapter_list = []
        for chapter in chapters:
            ch_title = chapter.get("title", "")
            ch_content = chapter.get("content", "")
            if ch_title and ch_content:
                chapter_list.append((ch_title, ch_content))
                print(f"[INFO] - 第{chapter.get('chapter_num', '?')}章: {ch_title} ({len(ch_content)}文字)")
            else:
                print(f"[WARNING] - 第{chapter.get('chapter_num', '?')}章: タイトルまたはコンテンツが空です")

        if not chapter_list:
            return {
                "errors": ["コンパイル可能な章がありません"],
                "logs": ["全ての章が空です"]
            }

        # LaTeX文書を作成
        latex_doc = create_latex_document(title, chapter_list)
        print(f"[INFO] LaTeX文書を生成しました（{len(latex_doc)}文字）")

        # LaTeX文書をファイルに保存（デバッグ用）
        output_dir = Path("./results/output")
        output_dir.mkdir(parents=True, exist_ok=True)
        latex_path = output_dir / "guideline.tex"
        with open(latex_path, 'w', encoding='utf-8') as f:
            f.write(latex_doc)
        print(f"[INFO] LaTeX文書を保存しました: {latex_path}")

        # PDFにコンパイル
        output_path = output_dir / "guideline.pdf"

        success, pdf_path, errors = compile_latex_to_pdf(
            latex_doc,
            str(output_path)
        )

        if success:
            print(f"[SUCCESS] PDFを生成しました: {pdf_path}")
            return {
                "final_pdf_path": pdf_path,
                "logs": [f"PDFを生成しました: {pdf_path}"]
            }
        else:
            print(f"[ERROR] PDFコンパイル失敗:")
            for error in errors[:10]:
                print(f"  - {error}")
            return {
                "errors": [f"PDFコンパイルエラー: {'; '.join(errors[:5])}"],
                "logs": ["PDFコンパイルに失敗しました（詳細はログを確認してください）"]
            }

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[ERROR] PDFコンパイルエラー詳細:\n{error_detail}")
        return {
            "errors": [f"PDFコンパイルエラー: {str(e)}"],
            "logs": ["PDFコンパイルに失敗しました"]
        }
