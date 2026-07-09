from . import controllers, models, services


def _update_checkout_step_labels(env):
    """Override checkout wizard step labels to Vietnamese."""
    Step = env['website.checkout.step'].sudo()

    label_map = {
        '/shop/cart': {
            'name': 'Giỏ hàng',
            'back_button_label': 'Về giỏ hàng',
        },
        '/shop/checkout': {
            'name': 'Giao hàng',
            'main_button_label': 'Tiếp tục',
            'back_button_label': 'Về giao hàng',
        },
        '/shop/payment': {
            'name': 'Thanh toán',
            'main_button_label': 'Đặt hàng',
        },
    }

    for href, vals in label_map.items():
        steps = Step.search([('step_href', '=', href)])
        if steps:
            steps.write(vals)
