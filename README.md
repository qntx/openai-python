<!-- markdownlint-disable MD033 MD041 -->

# openai-python

Drop-in OpenAI Python client with transparent [x402](https://www.x402.org/) payment support.

## Usage

```python
from x402_openai import prefer_scheme, X402OpenAI

client = X402OpenAI(evm="0x…")

multi = X402OpenAI(
    evm="0x…",
    svm="base58…",
    spend_controls={"max_amount_per_payment": "$0.50"},
    policies=[prefer_scheme("upto")],
)
```

### Retries

SDK retries are disabled by default (`max_retries=0`) because every retried request
that hits a 402 signs and may settle a new payment. Pass `max_retries > 0` to opt
back in; a retry after a paid request (timeout, 408/409/429/5xx) can settle another
payment.

The transport re-signs at most once, only when an x402 `on_payment_response` hook
reports a recovered result (a corrective 402 for cumulative batch-settlement
vouchers, which replaces a rejected voucher rather than paying twice); a custom hook
returning a recovered result therefore makes the transport sign once more and must
only do so for cumulative-voucher schemes.

With `max_retries > 0`, the SDK also retries a transport `PaymentError`, for example
a `ReadTimeout` on the paid request wrapped as `PaymentError`.

## License

Licensed under the MIT License ([LICENSE](LICENSE) or <https://opensource.org/licenses/MIT>).

Unless you explicitly state otherwise, any contribution intentionally submitted for inclusion in this project shall be licensed as above, without any additional terms or conditions.

---

<div align="center">

A **[QuantX](https://qntx.org)** open-source project.

<a href="https://qntx.org"><img alt="QuantX" width="369" src="https://raw.githubusercontent.com/qntx/.github/main/profile/qntx.svg" /></a>

Code is law. We write both.

</div>
