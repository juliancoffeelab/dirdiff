(function_definition
  declarator: (function_declarator
    declarator: [
      (identifier)
      (field_identifier)
    ] @fold.label)
  body: (compound_statement) @fold.function)

(function_definition
  declarator: (pointer_declarator
    declarator: (function_declarator
      declarator: [
        (identifier)
        (field_identifier)
      ] @fold.label))
  body: (compound_statement) @fold.function)

(function_definition
  body: (compound_statement) @fold.function)

(struct_specifier
  name: (_) @fold.label
  body: (field_declaration_list) @fold.class)

(union_specifier
  name: (_) @fold.label
  body: (field_declaration_list) @fold.class)

(enum_specifier
  name: (_) @fold.label
  body: (enumerator_list) @fold.class)

(struct_specifier
  body: (field_declaration_list) @fold.class)

(union_specifier
  body: (field_declaration_list) @fold.class)

(enum_specifier
  body: (enumerator_list) @fold.class)

(initializer_list) @fold.container
