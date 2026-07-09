/* PayOS cart banner — countdown timer + cancel handler */
(function () {
    'use strict';

    function initPayosBanner() {
        var banner = document.querySelector('.payos-pending-banner');
        if (!banner) return;

        // ---- Countdown timer ----
        var expiresAt = banner.getAttribute('data-expires-at');
        var countdownText = document.getElementById('payos-countdown-text');
        var timerEl = document.getElementById('payos-countdown');
        if (expiresAt && countdownText) {
            var expiry = new Date(expiresAt).getTime();
            var interval = setInterval(function () {
                var now = Date.now();
                var remaining = Math.max(0, Math.floor((expiry - now) / 1000));
                var mins = Math.floor(remaining / 60);
                var secs = remaining % 60;
                countdownText.textContent = String(mins).padStart(2, '0')
                    + ':' + String(secs).padStart(2, '0');

                if (remaining <= 60 && timerEl) {
                    timerEl.classList.add('expiring');
                }
                if (remaining <= 0) {
                    clearInterval(interval);
                    countdownText.textContent = 'Đã hết hạn';
                    if (timerEl) timerEl.classList.add('expiring');
                    // Reload the page after a short delay so the banner
                    // disappears and the cart returns to normal.
                    setTimeout(function () { location.reload(); }, 3000);
                }
            }, 1000);
        }

        // ---- Cancel button ----
        var cancelBtn = document.getElementById('payos-cancel-payment');
        if (cancelBtn) {
            cancelBtn.addEventListener('click', function () {
                var txId = parseInt(cancelBtn.getAttribute('data-tx-id'), 10);
                if (!txId) return;
                cancelBtn.disabled = true;
                cancelBtn.textContent = 'Đang huỷ...';

                fetch('/payment/payos/cancel_cart', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-Requested-With': 'XMLHttpRequest',
                    },
                    body: JSON.stringify({
                        jsonrpc: '2.0',
                        method: 'call',
                        params: { transaction_id: txId },
                    }),
                })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data && data.result && data.result.success) {
                        location.reload();
                    } else {
                        cancelBtn.disabled = false;
                        cancelBtn.textContent = 'Huỷ thanh toán';
                        alert(data && data.result && data.result.error
                            || 'Không thể huỷ thanh toán. Vui lòng thử lại.');
                    }
                })
                .catch(function () {
                    cancelBtn.disabled = false;
                    cancelBtn.textContent = 'Huỷ thanh toán';
                });
            });
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initPayosBanner);
    } else {
        initPayosBanner();
    }
})();
