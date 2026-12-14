(function_definition
  name: (identifier) @fold.label
  body: (block) @fold.function)

(class_definition
  name: (identifier) @fold.label
  body: (block) @fold.class)

[
  (dictionary)
  (list)
  (tuple)
  (set)
] @fold.container

(decorated_definition) @anchor

(pair
  key: (_) @anchor.label) @anchor
