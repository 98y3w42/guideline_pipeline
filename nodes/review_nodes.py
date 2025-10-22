"""
レビューフェーズのノード実装
"""

import json
from typing import Dict, Any, List
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage

from state import PipelineState, ReviewResult
from utils import LawAPIClient, check_latex_syntax
from prompts import (
    LAW_SEARCH_KEYWORDS_PROMPT,
    LAW_AUTHORITY_CHECK_PROMPT,
    CLARITY_CHECK_PROMPT,
    PUBLIC_COMMENT_BASE_PROMPT,
    PUBLIC_COMMENT_STAKEHOLDERS,
    PUBLIC_COMMENT_RESPONSE_PROMPT,
    LATEX_ERROR_FIX_PROMPT
)


def law_authority_check_node(state: PipelineState) -> Dict[str, Any]:
    """
    各章について法令権限範囲をチェックするノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.2)
    chapters_with_issues = []
    all_law_issues = []

    try:
        # 各章ごとにチェック
        for chapter in state.get("chapters", []):
            # 関連法令情報
            relevant_laws = "\n\n".join([
                f"【{law['law_title']}】\n{law['content'][:1000]}"
                for law in state.get("law_references", [])[:3]
            ])

            prompt = LAW_AUTHORITY_CHECK_PROMPT.format(
                chapter_content=chapter["content"],
                relevant_laws=relevant_laws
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

            issues_data = json.loads(response_text)
            issues = issues_data.get("issues", [])

            if issues:
                all_law_issues.extend([
                    f"第{chapter['chapter_num']}章: {issue['issue']}"
                    for issue in issues
                ])

            chapter_copy = chapter.copy()
            chapter_copy["_law_issues"] = issues
            chapters_with_issues.append(chapter_copy)

        return {
            "_chapters_with_law_issues": chapters_with_issues,  # 一時保存（chaptersは更新しない）
            "_law_check_issues": all_law_issues,
            "logs": [f"法令権限チェックが完了しました（{len(all_law_issues)}件の問題）"]
        }

    except Exception as e:
        return {
            "errors": [f"法令権限チェックエラー: {str(e)}"],
            "logs": ["法令権限チェックに失敗しました"]
        }


def clarity_check_node(state: PipelineState) -> Dict[str, Any]:
    """
    各章について平易性・明確性をチェックするノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.2)
    chapters_with_issues = []
    all_clarity_issues = []

    try:
        for chapter in state.get("chapters", []):
            prompt = CLARITY_CHECK_PROMPT.format(
                chapter_content=chapter["content"]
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

            issues_data = json.loads(response_text)
            issues = issues_data.get("issues", [])

            if issues:
                all_clarity_issues.extend([
                    f"第{chapter['chapter_num']}章: {issue['issue']}"
                    for issue in issues
                ])

            chapter_copy = chapter.copy()
            chapter_copy["_clarity_issues"] = issues
            chapters_with_issues.append(chapter_copy)

        return {
            "_chapters_with_clarity_issues": chapters_with_issues,  # 一時保存（chaptersは更新しない）
            "_clarity_check_issues": all_clarity_issues,
            "logs": [f"平易性・明確性チェックが完了しました（{len(all_clarity_issues)}件の問題）"]
        }

    except Exception as e:
        return {
            "errors": [f"平易性チェックエラー: {str(e)}"],
            "logs": ["平易性チェックに失敗しました"]
        }


def fix_law_clarity_issues_node(state: PipelineState) -> Dict[str, Any]:
    """
    法令権限と平易性の問題を修正するノード
    並列実行された law_authority_check と clarity_check の結果をマージして処理

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)
    fixed_chapters = []

    try:
        # 並列チェックの結果をマージ
        base_chapters = state.get("chapters", [])
        chapters_with_law = state.get("_chapters_with_law_issues", [])
        chapters_with_clarity = state.get("_chapters_with_clarity_issues", [])

        # 章番号でマッピングを作成
        law_issues_map = {ch.get("chapter_num"): ch.get("_law_issues", []) for ch in chapters_with_law}
        clarity_issues_map = {ch.get("chapter_num"): ch.get("_clarity_issues", []) for ch in chapters_with_clarity}

        for chapter in base_chapters:
            chapter_num = chapter.get("chapter_num")
            law_issues = law_issues_map.get(chapter_num, [])
            clarity_issues = clarity_issues_map.get(chapter_num, [])

            # 問題がある場合のみ修正
            if law_issues or clarity_issues:
                all_issues = law_issues + clarity_issues

                # 修正プロンプト
                prompt = f"""以下の章について、指摘された問題を修正してください。

【元の章内容】
{chapter["content"]}

【指摘事項】
{json.dumps(all_issues, ensure_ascii=False, indent=2)}

【修正要件】
1. 指摘された全ての問題を解決すること
2. LaTeX形式を維持すること
3. 「～である。」調を維持すること
4. 元の文章構造をできるだけ維持すること

修正後の章内容をLaTeX形式で出力してください。
"""

                response = llm.invoke([HumanMessage(content=prompt)])
                fixed_content = response.content.strip()

                # LaTeXコードブロックを除去
                if "```latex" in fixed_content:
                    latex_start = fixed_content.find("```latex") + 8
                    latex_end = fixed_content.find("```", latex_start)
                    fixed_content = fixed_content[latex_start:latex_end].strip()
                elif "```" in fixed_content:
                    latex_start = fixed_content.find("```") + 3
                    latex_end = fixed_content.find("```", latex_start)
                    fixed_content = fixed_content[latex_start:latex_end].strip()

                fixed_chapter = chapter.copy()
                fixed_chapter["content"] = fixed_content
                fixed_chapters.append(fixed_chapter)
            else:
                fixed_chapters.append(chapter)

        return {
            "chapters": fixed_chapters,
            "logs": ["指摘事項の修正が完了しました"]
        }

    except Exception as e:
        return {
            "errors": [f"修正エラー: {str(e)}"],
            "logs": ["修正に失敗しました"]
        }


def generate_public_comments_node(state: PipelineState) -> Dict[str, Any]:
    """
    各ステークホルダーのパブリックコメントを生成するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.6)
    public_comments = []

    try:
        # ガイドライン全体を文字列化
        full_guideline = "\n\n".join([
            f"【第{ch['chapter_num']}章: {ch['title']}】\n{ch['content'][:500]}..."
            for ch in state.get("chapters", [])
        ])

        # 各ステークホルダーのコメントを生成
        for key, stakeholder_info in PUBLIC_COMMENT_STAKEHOLDERS.items():
            prompt = PUBLIC_COMMENT_BASE_PROMPT.format(
                stakeholder_name=stakeholder_info["name"],
                full_guideline=full_guideline,
                stakeholder_description=stakeholder_info["description"],
                comment_perspectives=stakeholder_info["perspectives"]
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

            comment_data = json.loads(response_text)
            public_comments.append(comment_data)

        return {
            "_public_comments": public_comments,
            "logs": [f"{len(public_comments)}件のパブリックコメントを生成しました"]
        }

    except Exception as e:
        return {
            "errors": [f"パブリックコメント生成エラー: {str(e)}"],
            "logs": ["パブリックコメント生成に失敗しました"]
        }


def respond_to_comments_node(state: PipelineState) -> Dict[str, Any]:
    """
    パブリックコメントに対する対応を決定するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.4)
    comment_responses = []
    modifications_needed = []

    try:
        public_comments = state.get("_public_comments", [])

        for comment in public_comments:
            # コメント全体を文字列化
            comment_str = json.dumps(comment, ensure_ascii=False, indent=2)

            prompt = PUBLIC_COMMENT_RESPONSE_PROMPT.format(
                comment=comment_str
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

            response_data = json.loads(response_text)
            comment_responses.append({
                "stakeholder": comment.get("stakeholder", ""),
                "response": response_data
            })

            # 修正が必要な場合
            if response_data.get("response_type") == "modify":
                modifications = response_data.get("modifications", [])
                modifications_needed.extend(modifications)

        return {
            "_comment_responses": comment_responses,
            "_modifications_needed": modifications_needed,
            "logs": [
                f"パブリックコメントへの対応を決定しました（{len(modifications_needed)}件の修正）"
            ]
        }

    except Exception as e:
        return {
            "errors": [f"コメント対応決定エラー: {str(e)}"],
            "logs": ["コメント対応決定に失敗しました"]
        }


def apply_public_comment_modifications_node(state: PipelineState) -> Dict[str, Any]:
    """
    パブリックコメントに基づく修正を適用するノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.3)
    modified_chapters = list(state.get("chapters", []))

    try:
        modifications = state.get("_modifications_needed", [])

        if not modifications:
            return {
                "logs": ["パブリックコメントによる修正はありません"]
            }

        # 章ごとに修正を適用
        for mod in modifications:
            chapter_num_raw = mod.get("chapter_num", 0)

            # 章番号の抽出（"第2章" → 2, "2" → 2）
            try:
                if isinstance(chapter_num_raw, int):
                    chapter_num = chapter_num_raw
                else:
                    # 文字列から数字を抽出
                    import re
                    match = re.search(r'\d+', str(chapter_num_raw))
                    if match:
                        chapter_num = int(match.group())
                    else:
                        chapter_num = 0
            except (ValueError, TypeError):
                chapter_num = 0

            if chapter_num < 1 or chapter_num > len(modified_chapters):
                continue

            chapter_idx = chapter_num - 1
            chapter = modified_chapters[chapter_idx]

            # 修正プロンプト
            prompt = f"""以下の章について、パブリックコメントに基づく修正を行ってください。

【元の章内容】
{chapter["content"]}

【修正内容】
箇所: {mod.get("location", "")}
修正: {mod.get("modification", "")}

【修正要件】
1. 指定された箇所を修正すること
2. LaTeX形式を維持すること
3. 「～である。」調を維持すること

修正後の章内容をLaTeX形式で出力してください。
"""

            response = llm.invoke([HumanMessage(content=prompt)])
            modified_content = response.content.strip()

            # LaTeXコードブロックを除去
            if "```latex" in modified_content:
                latex_start = modified_content.find("```latex") + 8
                latex_end = modified_content.find("```", latex_start)
                modified_content = modified_content[latex_start:latex_end].strip()
            elif "```" in modified_content:
                latex_start = modified_content.find("```") + 3
                latex_end = modified_content.find("```", latex_start)
                modified_content = modified_content[latex_start:latex_end].strip()

            modified_chapters[chapter_idx] = {
                **chapter,
                "content": modified_content
            }

        return {
            "chapters": modified_chapters,
            "logs": [f"{len(modifications)}件の修正を適用しました"]
        }

    except Exception as e:
        return {
            "errors": [f"修正適用エラー: {str(e)}"],
            "logs": ["修正適用に失敗しました"]
        }


def final_latex_check_node(state: PipelineState) -> Dict[str, Any]:
    """
    最終的なLaTeX構文チェックと修正を行うノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    llm = ChatOpenAI(model=state["model_name"], temperature=0.2)
    final_chapters = []

    try:
        for chapter in state.get("chapters", []):
            content = chapter["content"]
            max_iterations = 3
            iteration = 0

            while iteration < max_iterations:
                is_valid, errors = check_latex_syntax(content)

                if is_valid or not errors:
                    break

                prompt = LATEX_ERROR_FIX_PROMPT.format(
                    latex_content=content,
                    errors="\n".join(errors[:10])
                )

                response = llm.invoke([HumanMessage(content=prompt)])
                fixed_content = response.content.strip()

                # LaTeXコードブロックを除去
                if "```latex" in fixed_content:
                    latex_start = fixed_content.find("```latex") + 8
                    latex_end = fixed_content.find("```", latex_start)
                    fixed_content = fixed_content[latex_start:latex_end].strip()
                elif "```" in fixed_content:
                    latex_start = fixed_content.find("```") + 3
                    latex_end = fixed_content.find("```", latex_start)
                    fixed_content = fixed_content[latex_start:latex_end].strip()

                content = fixed_content
                iteration += 1

            final_chapter = chapter.copy()
            final_chapter["content"] = content
            final_chapters.append(final_chapter)

        return {
            "chapters": final_chapters,
            "logs": ["最終LaTeX構文チェックが完了しました"]
        }

    except Exception as e:
        return {
            "errors": [f"最終LaTeX構文チェックエラー: {str(e)}"],
            "logs": ["最終LaTeX構文チェックに失敗しました"]
        }


def compile_final_pdf_node(state: PipelineState) -> Dict[str, Any]:
    """
    最終版のPDFをコンパイルするノード

    Args:
        state: パイプラインの状態

    Returns:
        更新された状態の一部
    """
    from utils import create_latex_document, compile_latex_to_pdf
    from pathlib import Path

    try:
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

        print(f"\n[INFO] 最終PDFコンパイル開始: {len(chapters)}章を統合")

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
        print(f"[INFO] 最終LaTeX文書を生成しました（{len(latex_doc)}文字）")

        output_dir = Path("./results/output")
        output_dir.mkdir(parents=True, exist_ok=True)

        # LaTeX文書をファイルに保存（デバッグ用）
        latex_path = output_dir / "guideline_improved.tex"
        with open(latex_path, 'w', encoding='utf-8') as f:
            f.write(latex_doc)
        print(f"[INFO] 最終LaTeX文書を保存しました: {latex_path}")

        output_path = output_dir / "guideline_improved.pdf"

        success, pdf_path, errors = compile_latex_to_pdf(
            latex_doc,
            str(output_path)
        )

        if success:
            print(f"[SUCCESS] 最終PDFを生成しました: {pdf_path}")

            # レビュー結果を保存
            review_result: ReviewResult = {
                "law_check_issues": state.get("_law_check_issues", []),
                "clarity_issues": state.get("_clarity_check_issues", []),
                "public_comments": state.get("_public_comments", []),
                "modifications": state.get("_modifications_needed", [])
            }

            return {
                "final_pdf_path": pdf_path,
                "review_result": review_result,
                "logs": [f"最終PDFを生成しました: {pdf_path}"]
            }
        else:
            print(f"[ERROR] 最終PDFコンパイル失敗:")
            for error in errors[:10]:
                print(f"  - {error}")
            return {
                "errors": [f"最終PDFコンパイルエラー: {'; '.join(errors[:5])}"],
                "logs": ["最終PDFコンパイルに失敗しました（詳細はログを確認してください）"]
            }

    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[ERROR] 最終PDFコンパイルエラー詳細:\n{error_detail}")
        return {
            "errors": [f"最終PDFコンパイルエラー: {str(e)}"],
            "logs": ["最終PDFコンパイルに失敗しました"]
        }
