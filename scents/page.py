"""A small stand-in for the browser's document: as much of it as screen.py uses. The terminal (cli.py) keeps its
page in one, and the tests check the page the story makes against the release's, so it writes HTML as Chrome does."""

from __future__ import annotations

VOID = {"br", "img", "input"}


def _escape_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace(" ", "&nbsp;")


def _escape_attribute(value: str) -> str:
    return value.replace("&", "&amp;").replace('"', "&quot;").replace(" ", "&nbsp;")


class JsNull:
    """What a lookup that finds nothing gives, as in the browser, where Pyodide hands JavaScript's null to Python as
    `jsnull`: false, but not None. Code that tests a lookup with `is None` fails here as it would there."""

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "jsnull"


jsnull = JsNull()


class Text:
    def __init__(self, data: str):
        self.data = data
        self.parentNode = None
        self.nodeType = 3

    @property
    def outerHTML(self) -> str:
        return _escape_text(self.data)

    @property
    def textContent(self) -> str:
        return self.data


class Style:
    def __init__(self, element: Element):
        object.__setattr__(self, "_element", element)

    def __setattr__(self, name: str, value: str) -> None:
        if name != "display":
            raise AttributeError(f"the stand-in style has no {name}")
        self._element.attributes["style"] = f"display: {value};"


class ClassList:
    def __init__(self, element: Element):
        self._element = element

    def add(self, name: str) -> None:
        names = self._element.className.split()
        if name not in names:
            self._element.className = " ".join([*names, name])

    def contains(self, name: str) -> bool:
        return name in self._element.className.split()


class Element:
    def __init__(self, tag: str):
        self.localName = tag.lower()
        self.attributes: dict[str, str] = {}
        self.childNodes: list = []
        self.parentNode = None
        self.nodeType = 1
        self.style = Style(self)
        self.classList = ClassList(self)

    @property
    def className(self) -> str:
        return self.attributes.get("class", "")

    @className.setter
    def className(self, value: str) -> None:
        self.attributes["class"] = value

    @property
    def id(self) -> str:
        return self.attributes.get("id", "")

    def setAttribute(self, name: str, value) -> None:
        self.attributes[name] = str(value)

    def getAttribute(self, name: str):
        return self.attributes.get(name)

    @property
    def textContent(self) -> str:
        return "".join(child.textContent for child in self.childNodes)

    @textContent.setter
    def textContent(self, value: str) -> None:
        self.replaceChildren()
        self.appendChild(Text(value))

    def appendChild(self, child):
        if child.parentNode is not None:
            child.parentNode.childNodes.remove(child)
        child.parentNode = self
        self.childNodes.append(child)
        return child

    def remove(self) -> None:
        if self.parentNode is not None:
            self.parentNode.childNodes.remove(self)
            self.parentNode = None

    def replaceChildren(self) -> None:
        for child in self.childNodes:
            child.parentNode = None
        self.childNodes = []

    def descendants(self):
        for child in self.childNodes:
            if isinstance(child, Element):
                yield child
                yield from child.descendants()

    def hidden(self) -> bool:
        """Whether it or an element it's in is `display: none`, as Playwright's visibility counts it."""
        element = self
        while element is not None:
            if element.attributes.get("style") == "display: none;":
                return True
            element = element.parentNode
        return False

    def inside(self, element: Element) -> bool:
        """Whether it's in that element (at any depth)."""
        ancestor = self.parentNode
        while ancestor is not None:
            if ancestor is element:
                return True
            ancestor = ancestor.parentNode
        return False

    def within(self, classes: str) -> bool:
        element = self.parentNode
        while element is not None:
            if classes in element.className.split():
                return True
            element = element.parentNode
        return False

    def closest(self, selector: str):
        """It, or the nearest element it's in, with the class: the browser's closest(), for a `.name` selector.
        With none, jsnull, as in the browser."""
        if not selector.startswith("."):
            raise ValueError(f"the stand-in's closest() takes a .class, not {selector}")
        element = self
        while element is not None:
            if selector[1:] in element.className.split():
                return element
            element = element.parentNode
        return jsnull

    @property
    def innerHTML(self) -> str:
        return "".join(child.outerHTML for child in self.childNodes)

    @property
    def outerHTML(self) -> str:
        attributes = "".join(f' {name}="{_escape_attribute(value)}"' for name, value in self.attributes.items())
        if self.localName in VOID:
            return f"<{self.localName}{attributes}>"
        return f"<{self.localName}{attributes}>{self.innerHTML}</{self.localName}>"


class Document:
    def __init__(self):
        self.body = Element("body")

    def createElement(self, tag: str) -> Element:
        return Element(tag)

    def getElementById(self, id: str):
        return next((element for element in self.body.descendants() if element.id == id), jsnull)

    def getElementsByClassName(self, name: str) -> list[Element]:
        return [element for element in self.body.descendants() if name in element.className.split()]


def game_page() -> Document:
    """The game's part of web/src/index.html: the menu's row, the window the story writes in, and Haven's hidden
    command line."""
    document = Document()
    row = document.body.appendChild(Element("nav"))
    row.className = "subnav"
    menu = row.appendChild(Element("div"))
    menu.className = "wrap"
    menu.setAttribute("id", "menu")
    main = document.body.appendChild(Element("main"))
    main.setAttribute("id", "haven")
    output = main.appendChild(Element("div"))
    output.setAttribute("id", "output")
    window = output.appendChild(Element("div"))
    window.setAttribute("id", "window0")
    prompt = main.appendChild(Element("form"))
    prompt.setAttribute("id", "lineinput")
    prompt.className = "force-hidden"
    return document
