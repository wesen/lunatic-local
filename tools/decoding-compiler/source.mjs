// Lexing shared by program, mode and inference-function declarations.
// Only literal values are decoded. Source files are never loaded as modules.
import ts from 'typescript'

export class Cursor {
  constructor(source, file = 'input.inference') {
    this.file = file
    this.starts = ts.computeLineStarts(source)
    this.scanner = ts.createScanner(ts.ScriptTarget.Latest, true, ts.LanguageVariant.Standard,
      source, diagnostic => this.error(diagnostic.message))
    this.advance()
  }

  advance() {
    this.kind = this.scanner.scan()
    if (this.kind === ts.SyntaxKind.GreaterThanToken) this.kind = this.scanner.reScanGreaterToken()
    this.token = this.scanner.getTokenText()
  }

  get location() {
    return ts.computeLineAndCharacterOfPosition(this.starts, this.scanner.getTokenStart())
  }

  get line() { return this.location.line + 1 }

  error(message, at = this.location) {
    throw Error(`${this.file}:${at.line + 1}:${at.character + 1}: ${message}`)
  }

  next() {
    const current = this.token
    if (!current) this.error('unexpected end of input')
    this.advance()
    return current
  }

  take(token) {
    if (this.token !== token) return false
    this.next()
    return true
  }

  expect(token) {
    if (!this.take(token)) this.error('expected ' + token)
  }

  id() {
    if (!/^[a-zA-Z_][a-zA-Z_0-9]*$/.test(this.token)) this.error('expected identifier')
    return this.next()
  }

  string() {
    if (this.kind !== ts.SyntaxKind.StringLiteral) this.error('expected string literal')
    const value = this.scanner.getTokenValue()
    this.next()
    return value
  }

  number() {
    const sign = this.take('-') ? -1 : 1
    if (this.kind !== ts.SyntaxKind.NumericLiteral) this.error('expected numeric literal')
    const value = sign * Number(this.scanner.getTokenValue())
    if (!Number.isFinite(value)) this.error('expected finite number')
    this.next()
    return value
  }
}
