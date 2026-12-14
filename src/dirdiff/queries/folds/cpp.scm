(function_definition
  declarator: (function_declarator
    declarator: [
      (identifier)
      (field_identifier)
      (qualified_identifier)
      (destructor_name)
      (operator_name)
      (template_function)
    ] @fold.label)
  body: (compound_statement) @fold.function)

(function_definition
  declarator: (pointer_declarator
    declarator: (function_declarator
      declarator: [
        (identifier)
        (field_identifier)
        (qualified_identifier)
        (destructor_name)
        (operator_name)
        (template_function)
      ] @fold.label))
  body: (compound_statement) @fold.function)

(function_definition
  declarator: (reference_declarator
    (function_declarator
      declarator: [
        (identifier)
        (field_identifier)
        (qualified_identifier)
        (destructor_name)
        (operator_name)
        (template_function)
      ] @fold.label))
  body: (compound_statement) @fold.function)

(function_definition
  body: (compound_statement) @fold.function)

(lambda_expression
  body: (compound_statement) @fold.function)

(class_specifier
  name: (_) @fold.label
  body: (field_declaration_list) @fold.class)

(struct_specifier
  name: (_) @fold.label
  body: (field_declaration_list) @fold.class)

(union_specifier
  name: (_) @fold.label
  body: (field_declaration_list) @fold.class)

(enum_specifier
  name: (_) @fold.label
  body: (enumerator_list) @fold.class)

(class_specifier
  body: (field_declaration_list) @fold.class)

(struct_specifier
  body: (field_declaration_list) @fold.class)

(union_specifier
  body: (field_declaration_list) @fold.class)

(enum_specifier
  body: (enumerator_list) @fold.class)

(namespace_definition
  name: (_) @fold.label
  body: (declaration_list) @fold.class)

(namespace_definition
  body: (declaration_list) @fold.class)

(linkage_specification
  value: (string_literal) @fold.label
  body: (declaration_list) @fold.class)

(initializer_list) @fold.container
