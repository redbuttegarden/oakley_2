import html
import json


def generate_suggested_prompt_buttons(prompts, csrf_token, post_url):
    buttons = []
    for prompt in prompts:
        escaped_label = html.escape(prompt)
        hx_vals_json = json.dumps({"message": prompt})
        escaped_hx_vals = html.escape(hx_vals_json)

        button_html = (
            f"<button class='prompt-button' "
            f"hx-post='{post_url}' "
            f'hx-headers=\'{{"X-CSRFToken": "{csrf_token}"}}\' '
            f"hx-vals='{escaped_hx_vals}' "
            f"hx-target='#chat-output-inner' "
            f"hx-swap='beforeend' "
            f"hx-indicator='.typing-indicator' "
            f"hx-disabled-elt='this' "
            f"hx-on::before-request='handleBeforeRequest(event)' "
            f"hx-on::after-swap='scrollToBottom()'>"
            f"{escaped_label}</button>"
        )
        buttons.append(button_html)

    return "\n".join(buttons)
