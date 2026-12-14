DEPRECATED(API struct batch batch_init(
        int32_t embd,
        int32_t n_seq_max),
        "use batch_ext_init instead");

DEPRECATED(API void batch_free(struct batch batch),
        "use batch_ext_free instead");

// Returns the batch index (>= 0), or the batch_ext_add() error codes.
API int32_t batch_ext_add_embd_row(struct batch_ext * batch, seq_id seq_id, int32_t row);

struct sampler_data {
    struct tensor * logits;
    struct tensor * probs;
    struct tensor * sampled;
    struct tensor * candidates;
};

// user code can implement the interface below in order to create custom sampler
struct sampler_i {
    void             (*apply) (      struct sampler * smpl, token_data_array * cur_p); // required
    void             (*reset) (      struct sampler * smpl);                           // can be NULL
    struct sampler * (*clone) (const struct sampler * smpl);                           // can be NULL if ctx is NULL
    void             (*free)  (      struct sampler * smpl);                           // can be NULL if ctx is NULL

    bool (*backend_init)(
            uint32_t n_outputs_max_per_seq);

    void (*backend_accept)(
            struct tensor * selected_token);

    void (*backend_apply)(
            struct sampler_data * data);
};

API struct sampler * sampler_chain_get(      struct sampler * chain, int32_t i);
API int32_t          sampler_chain_n  (const struct sampler * chain);

struct perf_context_data {
    double t_load_ms;
    double t_eval_ms;
    int32_t n_eval;
};
