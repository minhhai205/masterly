/**
 * One sentence per kind of model failure, shared by the model test and chat.
 * The provider's own text is not shown: it is long, in English, and can carry
 * request URLs. Pass these through `t`.
 */
export const MODEL_FAILURES: Record<string, string> = {
  model_auth: "The provider rejected the API key. Check the key and its permissions.",
  model_not_found:
    "The provider has no model with this ID, or the model cannot be used for this model type. Check the model ID.",
  model_rate_limited:
    "The provider's rate limit or quota has been reached. Try again later, or check the account's plan.",
  model_timeout: "The provider took too long to answer. Try again.",
  model_unreachable: "Could not reach the provider. Check its address and the network.",
  model_context_too_long: "The request is longer than this model can take.",
  model_rejected:
    "The provider refused the request. Check the model ID and the model's settings.",
  model_provider_error: "The provider had an error on its side. Try again later.",
  provider_transport: "The connection to the provider was lost. Try again.",
  reasoning_budget_exhausted:
    "The model spent its whole output budget thinking and wrote no answer. Try again.",
};

/** Failures the group owner fixes in the model settings, not by trying again. */
export const SETTINGS_FAILURES = new Set(["model_auth", "model_not_found", "model_rejected"]);
