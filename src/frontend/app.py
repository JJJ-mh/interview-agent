"""
Gradio 前端 — Interview Agent AI 求职助手

启动: python -m src.frontend.app
"""

import gradio as gr

from src.harness import AgentLoop, SkillLoader
from src.mcp_server import get_all_tools

skill_loader = SkillLoader()
tools = get_all_tools()
agent: AgentLoop = None  # noqa

WELCOME = {
    "interview": "👋 欢迎！告诉我你想练习的方向，比如「开始一场 Python 技术面试」或「我想练习系统设计」。",
    "resume": "👋 上传简历文件（PDF/Word），我来帮你分析优化。也可以直接粘贴简历文本。",
    "job_match": "👋 告诉我你的求职方向（AI应用 / AI Infra），我帮你匹配岗位。如果刚分析过简历，会自动用于匹配。",
}


def get_or_create_agent(module: str) -> AgentLoop:
    global agent
    if agent is None or agent.state is None or agent.state.module != module:
        agent = AgentLoop()
        agent.register_tools(tools)
        agent.setup(module=module)
    return agent


def chat(message: str, history: list[dict], module: str) -> tuple:
    if not message.strip():
        return "", history

    try:
        ag = get_or_create_agent(module)
        reply = ag.run(message)
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": reply})
        return "", history
    except Exception as e:
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": f"❌ {e}"})
        return "", history


def on_module_switch(module: str) -> tuple:
    global agent
    agent = None
    welcome = [{"role": "assistant", "content": WELCOME.get(module, "")}]
    return welcome, gr.update(visible=(module == "resume"))


def handle_file_upload(file, history: list[dict], module: str):
    if file is None:
        return history

    file_path = file.name if hasattr(file, "name") else str(file)
    ag = get_or_create_agent(module)

    from src.mcp_server.tools import parse_resume_file
    parsed = parse_resume_file(file_path)

    if parsed["success"]:
        resume_text = parsed["text"]
        history.append({"role": "user", "content": "上传了简历文件"})
        history.append({"role": "assistant", "content": f"解析完成（{len(resume_text)}字），正在分析..."})
        reply = ag.run(f"这是我的简历，请帮我全面分析：\n\n{resume_text}")
        history.append({"role": "assistant", "content": reply})
    else:
        history.append({"role": "user", "content": "上传了简历文件"})
        history.append({"role": "assistant", "content": f"解析失败：{parsed['error']}"})
    return history


def _do_reset(module: str) -> tuple:
    global agent
    agent = None
    return [], ""


THEME = gr.themes.Soft(primary_hue="blue", secondary_hue="gray")

HTML_HEADER = """
<div style="text-align:center; padding:12px 0 4px 0">
  <h1>🎯 Interview Agent</h1>
  <p style="color:#666; font-size:14px">
    AI 求职助手 — 简历优化 · 岗位推荐 · 模拟面试
  </p>
</div>
"""


def build_ui():
    with gr.Blocks(title="Interview Agent", theme=THEME, css="footer{display:none}") as demo:

        gr.HTML(HTML_HEADER)

        with gr.Row():
            with gr.Column(scale=1):
                module_radio = gr.Radio(
                    choices=[
                        ("🎯 模拟面试", "interview"),
                        ("📝 简历优化", "resume"),
                        ("🔍 岗位推荐", "job_match"),
                    ],
                    value="interview",
                    label="模块选择",
                )

                file_upload = gr.File(
                    label="📎 上传简历",
                    file_types=[".pdf", ".docx", ".doc", ".txt"],
                    visible=False,
                )

                reset_btn = gr.Button("🔄 重新开始", variant="secondary", size="sm")

            with gr.Column(scale=3):
                chatbot = gr.Chatbot(
                    label="对话",
                    height=520,
                    value=[{"role": "assistant", "content": WELCOME["interview"]}],
                )

                with gr.Row():
                    msg_input = gr.Textbox(
                        label="",
                        placeholder="输入消息，Enter 发送...",
                        lines=1,
                        max_lines=4,
                        scale=5,
                        show_label=False,
                    )
                    send_btn = gr.Button("▶", variant="primary", scale=1, min_width=48)

        # Events
        send_btn.click(chat, [msg_input, chatbot, module_radio], [msg_input, chatbot])
        msg_input.submit(chat, [msg_input, chatbot, module_radio], [msg_input, chatbot])
        module_radio.change(on_module_switch, [module_radio], [chatbot, file_upload])
        file_upload.upload(handle_file_upload, [file_upload, chatbot, module_radio], [chatbot])
        reset_btn.click(_do_reset, [module_radio], [chatbot, msg_input])

    return demo


if __name__ == "__main__":
    demo = build_ui()
    demo.launch(server_name="127.0.0.1", server_port=7860, share=False, theme=THEME)
