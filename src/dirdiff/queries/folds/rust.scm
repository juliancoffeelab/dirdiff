(function_item
  name: (identifier) @fold.label
  body: (block) @fold.function)

(impl_item
  type: (_) @fold.label
  body: (declaration_list) @fold.class)

(trait_item
  name: (type_identifier) @fold.label
  body: (declaration_list) @fold.class)

(array_expression) @fold.container

(struct_item
  name: (type_identifier) @anchor.label) @anchor

(enum_item
  name: (type_identifier) @anchor.label) @anchor
