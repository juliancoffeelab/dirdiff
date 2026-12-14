(function_declaration
  name: (identifier) @fold.label
  body: (statement_block) @fold.function)

(lexical_declaration
  (variable_declarator
    name: (identifier) @fold.label
    value: (function_expression
      body: (statement_block) @fold.function)))

(lexical_declaration
  (variable_declarator
    name: (identifier) @fold.label
    value: (arrow_function
      body: (statement_block) @fold.function)))

(variable_declaration
  (variable_declarator
    name: (identifier) @fold.label
    value: (arrow_function
      body: (statement_block) @fold.function)))

(class_declaration
  name: (type_identifier) @fold.label
  body: (class_body) @fold.class)

(method_definition
  name: (property_identifier) @fold.label
  body: (statement_block) @fold.function)

(method_definition
  name: (private_property_identifier) @fold.label
  body: (statement_block) @fold.function)

(interface_declaration
  name: (type_identifier) @fold.label
  body: (interface_body) @fold.class)

[
  (object)
  (array)
] @fold.container

(generator_function_declaration
  name: (identifier) @anchor.label) @anchor

(arrow_function) @anchor

(function_expression) @anchor

(pair
  key: (_) @anchor.label) @anchor

(method_definition
  name: (_) @anchor.label) @anchor
