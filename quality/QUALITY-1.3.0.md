# Capture quality 1.3.0

The sandboxed browser fixture suite passes 61 checks, covering lazy loading,
known broken images, selection-help links, normal variation controls, stock and
price counterprobes. Production worker version: 1.2.0.

Image reports describe only the bounded captured area. Variation-controls tests
are distinct from selection-help-link tests. At most twelve public variants are
selected; incomplete evidence stays not_verified. No cart button or form is submitted.

The scheduled workflow also runs the isolated fixture gate before public checks.
