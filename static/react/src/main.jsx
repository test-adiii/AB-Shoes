import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import "./app.css";

function useRoute() {
  const [path, setPath] = useState(window.location.pathname);
  useEffect(() => {
    const onPopState = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);
  const navigate = (nextPath) => {
    window.history.pushState({}, "", nextPath);
    setPath(nextPath);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  return [path, navigate];
}

function useProducts(category = "") {
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    const query = category ? `?category=${encodeURIComponent(category)}` : "";
    fetch(`/api/products${query}`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Unable to load products.");
        return response.json();
      })
      .then(setProducts)
      .catch((err) => {
        if (err.name !== "AbortError") setError(err.message);
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [category]);
  return { products, loading, error };
}

function useCategories() {
  const [categories, setCategories] = useState([]);
  useEffect(() => {
    fetch("/api/categories")
      .then((response) => {
        if (!response.ok) throw new Error("Unable to load categories.");
        return response.json();
      })
      .then(setCategories)
      .catch(() => setCategories([]));
  }, []);
  return categories;
}

function useSettings() {
  const [settings, setSettings] = useState({
    whatsapp_number: "03248712885",
    jazzcash_number: "03248712885",
    jazzcash_title: "Muhammad mushtaq raza",
    instagram_url: "",
    facebook_url: "",
    tiktok_url: "",
  });
  useEffect(() => {
    fetch("/api/settings")
      .then((response) => {
        if (!response.ok) throw new Error("Unable to load settings.");
        return response.json();
      })
      .then(setSettings)
      .catch(() => {});
  }, []);
  return settings;
}

function whatsappLink(number, message = "") {
  const digits = number.replace(/\D/g, "");
  const normalized = digits.startsWith("0") ? `92${digits.slice(1)}` : digits;
  return `https://wa.me/${normalized}${message ? `?text=${encodeURIComponent(message)}` : ""}`;
}

function categoryName(categories, slug) {
  return categories.find((category) => category.slug === slug)?.name || slug;
}

function BrandMark({ onNavigate }) {
  return (
    <button className="brand" onClick={() => onNavigate("/")} aria-label="AB Brand Shoes home">
      <span>AB</span> Brand Shoes
    </button>
  );
}

function Header({ categories, onNavigate }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const navigateAndClose = (path) => {
    setMenuOpen(false);
    onNavigate(path);
  };
  return (
    <header className="site-header navbar">
      <BrandMark onNavigate={onNavigate} />
      <button
        className="mobile-menu-toggle"
        type="button"
        aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
        aria-expanded={menuOpen}
        aria-controls="main-navigation"
        onClick={() => setMenuOpen((open) => !open)}
      >
        <span />
        <span />
        <span />
      </button>
      <nav
        id="main-navigation"
        className={menuOpen ? "open" : ""}
        aria-label="Main navigation"
      >
        {categories.map((category) => (
          <button key={category.id} onClick={() => navigateAndClose(`/category/${category.slug}`)}>
            {category.name}
          </button>
        ))}
      </nav>
    </header>
  );
}

function Home({ reduceMotion }) {
  return (
    <main className="landing-page">
      <motion.div
        className="landing-logo"
        initial={reduceMotion ? false : { opacity: 0, scale: .94 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: reduceMotion ? 0 : .7, ease: [0.22, 1, 0.36, 1] }}
      >
        <img
          className="landing-logo-background"
          src="/static/uploads/ab-shoes-frontpage.png"
          alt=""
          aria-hidden="true"
        />
        <picture>
  <source media="(max-width: 768px)" srcSet="/static/uploads/ab-shoes-mobile.png" />
  <img
    className="landing-logo-clear"
    src="/static/uploads/ab-shoes-frontpage.png"
    alt="AB Brand Shoes sports collection"
  />
</picture>
      </motion.div>
    </main>
  );
}

function ProductCard({ product, categories, index, onNavigate, reduceMotion }) {
  return (
    <motion.article
      className="product-card"
      initial={reduceMotion ? false : { opacity: 0, y: 28 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: reduceMotion ? 0 : index * 0.08, duration: reduceMotion ? 0 : 0.45 }}
      whileHover={reduceMotion ? undefined : { y: -8 }}
    >
      <button className="card-hit" onClick={() => onNavigate(`/product/${product.id}`)} aria-label={`View ${product.name}`}>
        <div className="card-image">
          <motion.img
            src={product.image_path}
            alt={product.name}
            whileHover={reduceMotion ? undefined : { scale: 1.06 }}
            transition={{ duration: reduceMotion ? 0 : 0.45 }}
          />
          {product.sold && <span className="sold-badge">SOLD</span>}
          <span>View shoe →</span>
        </div>
        <div className="card-copy">
          <p>{categoryName(categories, product.category)}</p>
          <h2>{product.name}</h2>
          <div className="card-meta">
            <strong>PKR {product.price.toLocaleString("en-PK")}</strong>
            <small>{product.colors.join(" / ")}</small>
          </div>
        </div>
      </button>
    </motion.article>
  );
}

function CategoryPage({ category, categories, onNavigate, reduceMotion }) {
  const { products, loading, error } = useProducts(category);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedSize, setSelectedSize] = useState("");
  const [minimumPrice, setMinimumPrice] = useState("");
  const [maximumPrice, setMaximumPrice] = useState("");
  const availableSizes = useMemo(
    () =>
      [...new Set(products.flatMap((product) => product.sizes))]
        .sort((a, b) => {
          const aNumber = Number(a);
          const bNumber = Number(b);
          if (!Number.isNaN(aNumber) && !Number.isNaN(bNumber)) return aNumber - bNumber;
          return String(a).localeCompare(String(b), undefined, { numeric: true });
        }),
    [products]
  );
  const filteredProducts = useMemo(
    () => {
      const minimum = minimumPrice === "" ? null : Number(minimumPrice);
      const maximum = maximumPrice === "" ? null : Number(maximumPrice);
      const normalizedQuery = searchQuery.trim().toLowerCase();
      return products.filter((product) => {
        const matchesName = !normalizedQuery || product.name.toLowerCase().includes(normalizedQuery);
        const matchesSize = !selectedSize || product.sizes.includes(selectedSize);
        const matchesMinimum = minimum === null || product.price >= minimum;
        const matchesMaximum = maximum === null || product.price <= maximum;
        return matchesName && matchesSize && matchesMinimum && matchesMaximum;
      });
    },
    [products, searchQuery, selectedSize, minimumPrice, maximumPrice]
  );
  const priceRangeInvalid =
    minimumPrice !== "" &&
    maximumPrice !== "" &&
    Number(minimumPrice) > Number(maximumPrice);

  return (
    <motion.main
      className={`category-page ${category}`}
      key={category}
      initial={reduceMotion ? false : { opacity: 0, x: 16 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -16 }}
      transition={{ duration: reduceMotion ? 0 : 0.35 }}
    >
      <div className="category-heading">
        <p>AB Brand {categoryName(categories, category)} Collection</p>
        <h1>{categoryName(categories, category)}</h1>
        <span>{filteredProducts.length} {filteredProducts.length === 1 ? "shoe" : "shoes"}</span>
      </div>
      {loading && <div className="status-message">Loading collection…</div>}
      {error && <div className="status-message error">{error}</div>}
      {!loading && !error && products.length > 0 && (
        <div className="collection-filters">
          <div className="name-search">
            <label htmlFor="shoe-name-search">Search by shoe name</label>
            <input
              id="shoe-name-search"
              type="search"
              placeholder="Type a shoe name"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
            />
          </div>
          {availableSizes.length > 0 && (
            <div className="size-filter">
              <label htmlFor="shoe-size-filter">Filter by shoe size</label>
              <select
                id="shoe-size-filter"
                value={selectedSize}
                onChange={(event) => setSelectedSize(event.target.value)}
              >
                <option value="">All sizes</option>
                {availableSizes.map((size) => (
                  <option key={size} value={size}>{size}</option>
                ))}
              </select>
            </div>
          )}
          <div className="price-filter">
            <span>Price range (PKR)</span>
            <label htmlFor="minimum-price">
              <span className="sr-only">Minimum price</span>
              <input
                id="minimum-price"
                type="number"
                min="0"
                step="1"
                placeholder="Min"
                value={minimumPrice}
                onChange={(event) => setMinimumPrice(event.target.value)}
              />
            </label>
            <span aria-hidden="true">–</span>
            <label htmlFor="maximum-price">
              <span className="sr-only">Maximum price</span>
              <input
                id="maximum-price"
                type="number"
                min="0"
                step="1"
                placeholder="Max"
                value={maximumPrice}
                onChange={(event) => setMaximumPrice(event.target.value)}
              />
            </label>
          </div>
        </div>
      )}
      {priceRangeInvalid && (
        <p className="filter-error" role="alert">Minimum price cannot be greater than maximum price.</p>
      )}
      {!loading && !error && products.length === 0 && (
        <div className="empty-category">
          <h2>No shoes here yet.</h2>
          <p>New {categoryName(categories, category).toLowerCase()} are coming soon.</p>
        </div>
      )}
      {!loading && !error && products.length > 0 && filteredProducts.length === 0 && (
        <div className="empty-category">
          <h2>No shoes match these filters.</h2>
          <p>Try another shoe name, size, or price range to see more of this collection.</p>
        </div>
      )}
      <div className="product-grid">
        {filteredProducts.map((product, index) => (
          <ProductCard
            key={product.id}
            product={product}
            categories={categories}
            index={index}
            onNavigate={onNavigate}
            reduceMotion={reduceMotion}
          />
        ))}
      </div>
    </motion.main>
  );
}

function ProductDetail({ productId, categories, onNavigate, reduceMotion }) {
  const [product, setProduct] = useState(null);
  const [error, setError] = useState("");
  const [selectedSize, setSelectedSize] = useState("");
  const [orderStep, setOrderStep] = useState(null);
  const [sizeError, setSizeError] = useState("");
  const [customerAddress, setCustomerAddress] = useState("");
  const [addressError, setAddressError] = useState("");
  const settings = useSettings();
  useEffect(() => {
    fetch(`/api/products/${productId}`)
      .then((response) => {
        if (!response.ok) throw new Error("Product not found.");
        return response.json();
      })
      .then(setProduct)
      .catch((err) => setError(err.message));
  }, [productId]);

  if (error) return <main className="status-message error">{error}</main>;
  if (!product) return <main className="status-message">Loading shoe…</main>;

  const openOrderFlow = () => {
    if (!selectedSize) {
      setSizeError("Please select a size before ordering.");
      return;
    }
    setSizeError("");
    setOrderStep("confirm");
  };

  const sendOrderToWhatsApp = () => {
    if (!customerAddress.trim()) {
      setAddressError("Please enter your name and address.");
      return;
    }
    const message = [
      "Hello AB Brand Shoes!",
      "",
      "I want to place an order:",
      `Product: ${product.name}`,
      `Size: ${selectedSize}`,
      `Price: PKR ${product.price.toLocaleString("en-PK")}`,
      `Category: ${categoryName(categories, product.category)}`,
      "",
      "Payment method: JazzCash",
      `JazzCash number: ${settings.jazzcash_number}`,
      `Title: ${settings.jazzcash_title}`,
      "",
      `Name & Address: ${customerAddress.trim()}`,
      "",
      "Please confirm my order.",
    ].join("\n");
    window.open(
      whatsappLink(settings.whatsapp_number, message),
      "_blank",
      "noopener,noreferrer"
    );
    setOrderStep(null);
  };

  return (
    <motion.main
      className="detail-page"
      initial={reduceMotion ? false : { opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: reduceMotion ? 0 : 0.45 }}
    >
      <button className="back-link" onClick={() => onNavigate(`/category/${product.category}`)}>← Back to collection</button>
      <div className="detail-grid">
        <motion.div initial={reduceMotion ? false : { opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }}>
          <LookAroundViewer product={product} reduceMotion={reduceMotion} />
        </motion.div>
        <motion.div className="detail-copy" initial={reduceMotion ? false : { opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }}>
          <p className="eyebrow">{categoryName(categories, product.category)}</p>
          <h1>{product.name}</h1>
          {product.sold && <span className="sold-badge detail-sold-badge">SOLD</span>}
          <strong className="detail-price">PKR {product.price.toLocaleString("en-PK")}</strong>
          <p className="description">{product.description}</p>
          <div className="detail-spec">
            <span>Available sizes</span>
            <div className="size-options">
              {product.sizes.map((size) => (
                <button
                  key={size}
                  className={selectedSize === size ? "selected" : ""}
                  type="button"
                  onClick={() => {
                    setSelectedSize(size);
                    setSizeError("");
                  }}
                  aria-pressed={selectedSize === size}
                >
                  {size}
                </button>
              ))}
            </div>
            {sizeError && <p className="size-error" role="alert">{sizeError}</p>}
          </div>
          <div className="detail-spec">
            <span>Colors</span>
            <p>{product.colors.join(" / ")}</p>
          </div>
          <div className="detail-spec">
            <span>Stock</span>
            <p>{product.stock_quantity > 0 ? `${product.stock_quantity} pairs available` : "Currently unavailable"}</p>
          </div>
          <button className="order-now" type="button" onClick={openOrderFlow} disabled={product.sold}>
            {product.sold ? "Sold" : "Order Now"}
          </button>
        </motion.div>
      </div>
      <AnimatePresence>
        {orderStep && (
          <motion.div
            className="order-modal-backdrop"
            initial={reduceMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onMouseDown={(event) => {
              if (event.target === event.currentTarget) setOrderStep(null);
            }}
          >
            <motion.section
              className="order-modal"
              role="dialog"
              aria-modal="true"
              aria-labelledby="order-modal-title"
              initial={reduceMotion ? false : { opacity: 0, y: 24, scale: .96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 18, scale: .97 }}
            >
              <button
                className="order-modal-close"
                type="button"
                onClick={() => setOrderStep(null)}
                aria-label="Close order window"
              >
                ×
              </button>
              {orderStep === "confirm" ? (
                <>
                  <p className="order-eyebrow">Confirm your order</p>
                  <h2 id="order-modal-title">Is everything correct?</h2>
                  <div className="order-summary">
                    <span>Product<strong>{product.name}</strong></span>
                    <span>Size<strong>{selectedSize}</strong></span>
                    <span>Price<strong>PKR {product.price.toLocaleString("en-PK")}</strong></span>
                  </div>
                  <button className="order-confirm" type="button" onClick={() => setOrderStep("payment")}>
                    Confirm Order
                  </button>
                </>
              ) : (
                <>
                  <p className="order-eyebrow">Complete your payment</p>
                  <h2 id="order-modal-title">Pay with JazzCash</h2>
                  <div className="payment-details">
                    <span>JazzCash</span>
                    <strong>{settings.jazzcash_number}</strong>
                    <span>Title</span>
                    <strong>{settings.jazzcash_title}</strong>
                  </div>
                  <p className="payment-note">
                    Pay the product price, then confirm below to send your order details on WhatsApp.
                  </p>
                  <label className="customer-address" htmlFor="customer-address">
                    <span>Name of Address</span>
                    <textarea
                      id="customer-address"
                      value={customerAddress}
                      onChange={(event) => {
                        setCustomerAddress(event.target.value);
                        setAddressError("");
                      }}
                      placeholder="Full name and complete delivery address"
                      required
                    />
                  </label>
                  {addressError && <p className="address-error" role="alert">{addressError}</p>}
                  <button className="order-confirm" type="button" onClick={sendOrderToWhatsApp}>
                    Confirm Payment & Open WhatsApp
                  </button>
                </>
              )}
            </motion.section>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.main>
  );
}

function LookAroundViewer({ product, reduceMotion }) {
  const images = useMemo(
    () => product.image_paths?.length ? product.image_paths : [product.image_path],
    [product.image_paths, product.image_path]
  );
  const [framePosition, setFramePosition] = useState(0);
  const [dragging, setDragging] = useState(false);
  const dragStart = useRef(0);
  const dragIndex = useRef(0);
  const draggingRef = useRef(false);
  const currentPositionRef = useRef(0);
  const targetPositionRef = useRef(0);
  const animationFrameRef = useRef(null);
  const frameCount = images.length;
  const activeIndex = frameCount > 1
    ? Math.round(framePosition) % frameCount
    : 0;
  const angle = frameCount > 1
    ? Math.round((activeIndex / frameCount) * 360)
    : 0;
  const baseIndex = frameCount > 1 ? Math.floor(framePosition) % frameCount : 0;
  const nextIndex = frameCount > 1 ? (baseIndex + 1) % frameCount : 0;
  const blend = frameCount > 1 ? framePosition - Math.floor(framePosition) : 0;

  useEffect(() => {
    images.forEach((src) => {
      const image = new Image();
      image.src = src;
    });
  }, [images]);

  useEffect(() => () => {
    if (animationFrameRef.current !== null) {
      cancelAnimationFrame(animationFrameRef.current);
    }
  }, []);

  const normalizePosition = (position) => {
    if (frameCount <= 1) return 0;
    return ((position % frameCount) + frameCount) % frameCount;
  };

  const setTargetPosition = (position, wrap = false) => {
    const target = wrap ? normalizePosition(position) : position;
    targetPositionRef.current = target;

    if (reduceMotion) {
      currentPositionRef.current = target;
      setFramePosition(target);
      return;
    }

    if (animationFrameRef.current !== null) {
      cancelAnimationFrame(animationFrameRef.current);
    }

    const animate = () => {
      let delta = targetPositionRef.current - currentPositionRef.current;
      if (wrap) {
        delta = ((delta + frameCount / 2) % frameCount) - frameCount / 2;
      }
      currentPositionRef.current += delta * 0.16;
      if (Math.abs(delta) < 0.004) {
        currentPositionRef.current = targetPositionRef.current;
      }
      const normalized = normalizePosition(currentPositionRef.current);
      currentPositionRef.current = normalized;
      setFramePosition(normalized);

      if (Math.abs(delta) >= 0.004) {
        animationFrameRef.current = requestAnimationFrame(animate);
      } else {
        animationFrameRef.current = null;
      }
    };
    animationFrameRef.current = requestAnimationFrame(animate);
  };

  const updateFrameFromCursor = (clientX, rect) => {
    if (frameCount <= 1) return;
    const position = Math.max(0, Math.min(clientX - rect.left, rect.width));
    const frameIndex = (position / Math.max(rect.width, 1)) * (frameCount - 1);
    setTargetPosition(frameIndex);
  };

  const updateFrame = (clientX, viewerWidth) => {
    if (frameCount <= 1) return;
    const delta = clientX - dragStart.current;
    const frameOffset = (delta / Math.max(viewerWidth, 1)) * frameCount;
    setTargetPosition(dragIndex.current + frameOffset, true);
  };

  const handlePointerDown = (event) => {
    if (frameCount <= 1 || event.pointerType === "mouse") return;
    event.currentTarget.setPointerCapture(event.pointerId);
    dragStart.current = event.clientX;
    dragIndex.current = currentPositionRef.current;
    draggingRef.current = true;
    setDragging(true);
  };

  const handlePointerMove = (event) => {
    if (event.pointerType === "mouse" && !draggingRef.current) {
      updateFrameFromCursor(event.clientX, event.currentTarget.getBoundingClientRect());
    } else if (draggingRef.current) {
      updateFrame(event.clientX, event.currentTarget.getBoundingClientRect().width);
    }
  };

  const handlePointerUp = () => {
    draggingRef.current = false;
    setDragging(false);
  };

  const handleKeyDown = (event) => {
    if (frameCount <= 1 || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    const direction = event.key === "ArrowRight" ? 1 : -1;
    setTargetPosition(currentPositionRef.current + direction, true);
  };

  return (
    <div className="look-around">
      <div
        className={`detail-image ${dragging ? "dragging" : ""}`}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        onKeyDown={handleKeyDown}
        role={frameCount > 1 ? "slider" : "img"}
        tabIndex={frameCount > 1 ? 0 : undefined}
        aria-label={frameCount > 1 ? `360 degree view of ${product.name}` : product.name}
        aria-valuemin={frameCount > 1 ? 0 : undefined}
        aria-valuemax={frameCount > 1 ? 360 : undefined}
        aria-valuenow={frameCount > 1 ? angle : undefined}
        aria-valuetext={frameCount > 1 ? `${angle} degrees` : undefined}
      >
        <img
          className="rotation-frame"
          src={images[baseIndex]}
          alt={`${product.name} view ${baseIndex + 1}`}
          draggable="false"
          style={{ opacity: 1 - blend }}
        />
        {frameCount > 1 && (
          <img
            className="rotation-frame"
            src={images[nextIndex]}
            alt=""
            aria-hidden="true"
            draggable="false"
            style={{ opacity: blend }}
          />
        )}
        {images.length > 1 && (
          <>
            <span className="rotation-badge">360°</span>
            <span className="look-around-hint">Move cursor for a complete 360° walkaround</span>
          </>
        )}
      </div>
      {images.length > 1 && (
        <div className="image-thumbnails" aria-label="Product images">
          {images.map((image, index) => (
            <button
              key={image}
              className={index === activeIndex ? "active" : ""}
              onClick={() => setTargetPosition(index)}
              aria-label={`Show image ${index + 1}`}
            >
              <img src={image} alt="" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function App() {
  const [path, navigate] = useRoute();
  const categories = useCategories();
  const settings = useSettings();
  const reduceMotion = useReducedMotion();
  const route = useMemo(() => {
    const categoryMatch = path.match(/^\/category\/([^/]+)$/);
    const productMatch = path.match(/^\/product\/(\d+)$/);
    if (categoryMatch) return { page: "category", category: categoryMatch[1] };
    if (productMatch) return { page: "product", id: productMatch[1] };
    return { page: "home" };
  }, [path]);

  return (
    <div className={`app ${route.page === "home" ? "landing-view" : ""}`}>
      <Header categories={categories} onNavigate={navigate} />
      <AnimatePresence mode="wait">
        {route.page === "home" && (
          <Home key="home" reduceMotion={reduceMotion} />
        )}
        {route.page === "category" && (
          <CategoryPage key={route.category} category={route.category} categories={categories} onNavigate={navigate} reduceMotion={reduceMotion} />
        )}
        {route.page === "product" && (
          <ProductDetail key={route.id} productId={route.id} categories={categories} onNavigate={navigate} reduceMotion={reduceMotion} />
        )}
      </AnimatePresence>
      <div className="floating-socials" aria-label="Social links">
        <a
          className="whatsapp"
          href={whatsappLink(settings.whatsapp_number)}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="Chat with AB Brand Shoes on WhatsApp"
          title="WhatsApp"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <path d="M12 2a9.7 9.7 0 0 0-8.4 14.6L2 22l5.6-1.5A9.8 9.8 0 1 0 12 2Zm0 17.6c-1.5 0-3-.4-4.2-1.2l-3 .8.8-2.9A7.7 7.7 0 1 1 12 19.6Zm4.3-5.8c-.2-.1-1.4-.7-1.6-.8-.2-.1-.4-.1-.6.1-.2.3-.7.8-.8 1-.2.2-.3.2-.6.1-1.5-.8-2.5-1.4-3.5-3.2-.3-.5.3-.5.8-1.5.1-.2.1-.4 0-.5l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5c-.2 0-.5.1-.8.4-.3.3-1 1-1 2.5s1.1 2.9 1.2 3.1c.1.2 2.1 3.2 5.1 4.5 1.9.8 2.6.9 3.5.8.6-.1 1.4-.6 1.6-1.1.2-.6.2-1.1.1-1.2-.1-.1-.3-.2-.5-.3Z" />
          </svg>
        </a>
        <a
          className="instagram"
          href={settings.instagram_url}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="Visit AB Brand Shoes on Instagram"
          title="Instagram"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <path d="M7 2h10a5 5 0 0 1 5 5v10a5 5 0 0 1-5 5H7a5 5 0 0 1-5-5V7a5 5 0 0 1 5-5Zm0 2a3 3 0 0 0-3 3v10a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3V7a3 3 0 0 0-3-3H7Zm10.5 1.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3ZM12 7a5 5 0 1 1 0 10 5 5 0 0 1 0-10Zm0 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z" />
          </svg>
        </a>
        {settings.facebook_url && (
          <a
            className="facebook"
            href={settings.facebook_url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Visit AB Brand Shoes on Facebook"
            title="Facebook"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <path d="M14 8h3V4h-3c-3.3 0-5 2-5 5v2H6v4h3v7h4v-7h3l1-4h-4V9c0-.7.3-1 1-1Z" />
            </svg>
          </a>
        )}
        <a
          className="tiktok"
          href={settings.tiktok_url}
          target="_blank"
          rel="noopener noreferrer"
          aria-label="Visit AB Brand Shoes on TikTok"
          title="TikTok"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <path fill="#25f4ee" d="M16.7 2c.3 2.2 1.5 3.8 3.7 4.5v3.2a8.8 8.8 0 0 1-3.7-1v7.2a6.1 6.1 0 1 1-5.2-6v3.3a3 3 0 1 0 2 2.8V2h3.2Z" transform="translate(-.8 .2)" />
            <path fill="#fe2c55" d="M16.7 2c.3 2.2 1.5 3.8 3.7 4.5v3.2a8.8 8.8 0 0 1-3.7-1v7.2a6.1 6.1 0 1 1-5.2-6v3.3a3 3 0 1 0 2 2.8V2h3.2Z" transform="translate(.8 -.2)" />
            <path fill="#111" d="M16.7 2c.3 2.2 1.5 3.8 3.7 4.5v3.2a8.8 8.8 0 0 1-3.7-1v7.2a6.1 6.1 0 1 1-5.2-6v3.3a3 3 0 1 0 2 2.8V2h3.2Z" />
          </svg>
        </a>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
