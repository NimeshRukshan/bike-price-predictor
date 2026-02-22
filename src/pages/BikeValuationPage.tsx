import React, { useState, useEffect } from 'react';
import {
  Box, Container, Typography, Grid, Card, CardContent,
  TextField, MenuItem, Button, CircularProgress, Fade, Chip,
} from '@mui/material';
import { TrendingUp, TrendingDown, Info, Bike, BarChart2 } from 'lucide-react';
import {
  Chart as ChartJS, CategoryScale, LinearScale, BarElement,
  Title, Tooltip, Legend, LineElement, PointElement, TooltipItem,
} from 'chart.js';
import { Chart } from 'react-chartjs-2';

ChartJS.register(
  CategoryScale, LinearScale, BarElement,
  LineElement, PointElement, Title, Tooltip, Legend
);

// ── Types ─────────────────────────────────────────────────────────────────
interface FormOptions {
  brands: string[];
  conditions: string[];
  locations: string[];
  models?: Record<string, string[]>;
}

interface TopFeature {
  feature: string;
  impact: number;
}

interface PredictionResponse {
  predicted_price: number;
  segment: string;
  shap_image_base64: string;
  top_features: TopFeature[];
  base_value: number;
  location_known: boolean;
}

interface MarketInsights {
  selected_city: string;
  locations: string[];
  median_prices: number[];
  counts: number[];
}

// ── Constants ──────────────────────────────────────────────────────────────
const ACCENT = '#e63946';
const ACCENT_DARK = '#c1121f';
const API = 'http://localhost:8000';

const FALLBACK_OPTIONS: FormOptions = {
  brands: ['Honda', 'Yamaha', 'TVS', 'Bajaj', 'Hero', 'Suzuki', 'Royal Enfield', 'KTM'],
  conditions: ['Brand New', 'Excellent', 'Good', 'Fair'],
  locations: ['Colombo', 'Kandy', 'Galle', 'Matara', 'Negombo', 'Kurunegala', 'Ratnapura'],
};

// ── Component ──────────────────────────────────────────────────────────────
const BikeValuationPage: React.FC = () => {
  const [formData, setFormData] = useState({
    Brand    : '',
    Model    : '',
    Year     : '',
    Mileage  : '',
    EngineCC : '',
    Condition: '',
  });

  const [formOptions, setFormOptions] = useState<FormOptions>(FALLBACK_OPTIONS);
  const [optionsLoading, setOptionsLoading] = useState(true);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<PredictionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Partial<typeof formData>>({});
  const [marketData, setMarketData] = useState<MarketInsights | null>(null);
  const [marketLoading, setMarketLoading] = useState(false);
  const [marketError, setMarketError] = useState<string | null>(null);
  const [shapImgError, setShapImgError] = useState(false);

  // ── Load form options ────────────────────────────────────────────────────
  useEffect(() => {
    const load = async () => {
      try {
        const res = await fetch(`${API}/form-options`);
        if (res.ok) {
          const data: FormOptions = await res.json();
          setFormOptions(data);
          setFormData(prev => ({
            ...prev,
            Brand    : prev.Brand     || data?.brands?.[0]     || '',
            Model    : prev.Model     || '',
            Condition: prev.Condition || 'Good',
          }));
        }
      } catch {
        setFormData(prev => ({
          ...prev,
          Brand    : prev.Brand     || FALLBACK_OPTIONS.brands[0],
          Model    : prev.Model     || '',
          Condition: prev.Condition || 'Good',
        }));
      } finally {
        setOptionsLoading(false);
      }
    };
    load();
  }, []);


  // ── Handlers ─────────────────────────────────────────────────────────────
  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target;
    setFormData(prev => {
      const next = { ...prev, [name]: value };
      if (name === 'Brand') {
        next.Model = '';
      }
      if (name === 'Model') {
        const match = value.match(/\b(\d{2,4})\b/);
        if (match) {
          const cc = parseInt(match[1]);
          if (cc >= 50 && cc <= 2000) {
            next.EngineCC = match[1];
          }
        }
      }
      return next;
    });
    setFieldErrors(prev => ({ 
      ...prev, 
      [name]: undefined,
      ...(name === 'Model' ? { EngineCC: undefined } : {})
    }));
  };

  const validate = (): boolean => {
    const errs: Partial<typeof formData> = {};
    const year = Number(formData.Year);
    const mileage = Number(formData.Mileage);
    const cc = Number(formData.EngineCC);

    if (!formData.Year || isNaN(year) || year < 1985 || year > 2026)
      errs.Year = 'Enter a valid year (1985–2026).';
    if (!formData.Mileage || isNaN(mileage) || mileage < 0 || mileage > 500000)
      errs.Mileage = 'Enter mileage in km (0–500,000).';
    if (!formData.EngineCC || isNaN(cc) || cc < 50 || cc > 2000)
      errs.EngineCC = 'Enter engine size in CC (50–2000).';

    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMarketError(null);
    if (!validate()) return;

    setLoading(true);
    setMarketLoading(true);
    setResult(null);
    setMarketData(null);
    setShapImgError(false);

    try {
      const predReq = fetch(`${API}/predict`, {
        method : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body   : JSON.stringify({
          Brand    : formData.Brand,
          Model    : formData.Model,
          Year     : Number(formData.Year),
          Mileage  : Number(formData.Mileage),
          EngineCC : Number(formData.EngineCC),
          Condition: formData.Condition,
        }),
      });

      const params = new URLSearchParams({
        brand    : formData.Brand,
        model    : formData.Model,
        year     : formData.Year || '0',
        engine_cc: formData.EngineCC || '0',
        mileage  : formData.Mileage || '0',
      });
      const mktReq = fetch(`${API}/market-insights?${params}`);

      const [predRes, mktRes] = await Promise.all([predReq, mktReq]);

      if (!predRes.ok) throw new Error('Failed to get prediction from backend.');
      setResult(await predRes.json());

      if (mktRes.ok) {
        const data: MarketInsights = await mktRes.json();
        if (data.locations?.length > 0) {
          setMarketData(data);
        } else {
          setMarketError('No market data for this selection.');
        }
      } else {
        setMarketError('Failed to format market insights.');
      }

    } catch (err: any) {
      setError(err.message || 'Unexpected error.');
    } finally {
      setLoading(false);
      setMarketLoading(false);
    }
  };

  // ── Formatters ───────────────────────────────────────────────────────────
  const fmt = (v: number) =>
    new Intl.NumberFormat('en-LK', { style: 'currency', currency: 'LKR', maximumFractionDigits: 0 }).format(v);

  const fmtShort = (v: number) => fmt(v).replace('LKR\xa0', '');

  // ── Field config (shared sx) ─────────────────────────────────────────────
  const fieldSx = {
    '& .MuiOutlinedInput-root': {
      borderRadius: 2,
      '&.Mui-focused fieldset': { borderColor: ACCENT },
    },
    '& .MuiInputLabel-root.Mui-focused': { color: ACCENT },
  };

  // ─────────────────────────────────────────────────────────────────────────
  return (
    <Box sx={{ minHeight: '100vh', bgcolor: '#f8fafc', pt: 10, pb: 8 }}>
      <Container maxWidth="lg">

        {/* ── Page Header ─────────────────────────────────────────────── */}
        <Box sx={{ mb: 5, textAlign: 'center' }}>
          <Typography
            variant="h3"
            fontWeight="800"
            sx={{ color: '#0f172a', letterSpacing: '-0.02em', mb: 2 }}
          >
            Used Motorcycle&nbsp;
            <span style={{ color: ACCENT }}>Price Predictor</span>
          </Typography>
          <Typography
            variant="subtitle1"
            sx={{ color: '#64748b', maxWidth: '620px', mx: 'auto', fontSize: '1.1rem' }}
          >
            Powered by <strong>XGBoost Machine Learning</strong>. Enter your bike's
            details to get an AI-driven price estimate with transparent SHAP explanations.
          </Typography>
        </Box>

        <Grid container spacing={4}>
          {/* ── Input Form ──────────────────────────────────────────────── */}
          <Grid item xs={12} md={5}>
            <Fade in timeout={600}>
              <Card
                elevation={0}
                sx={{
                  borderRadius: 3,
                  bgcolor: 'white',
                  border: '1px solid #e2e8f0',
                  boxShadow: '0 10px 15px -3px rgba(0,0,0,0.05)',
                  transition: 'transform 0.3s ease, box-shadow 0.3s ease',
                  '&:hover': {
                    transform: 'translateY(-4px)',
                    boxShadow: '0 20px 25px -5px rgba(0,0,0,0.1)',
                  },
                }}
              >
                {/* Card header */}
                <Box sx={{ bgcolor: '#f1f5f9', py: 2.5, px: 4, borderBottom: '1px solid #e2e8f0' }}>
                  <Typography
                    variant="h6"
                    fontWeight="700"
                    sx={{ color: '#1e293b', display: 'flex', alignItems: 'center', gap: 1 }}
                  >
                    <Bike size={20} color={ACCENT} />
                    Bike Specifications
                  </Typography>
                </Box>

                <CardContent sx={{ p: 4 }}>
                  <form onSubmit={handleSubmit} noValidate>
                    <Grid container spacing={3}>

                      {/* Brand */}
                      <Grid item xs={12} sm={6}>
                        <TextField
                          select fullWidth label="Brand" name="Brand"
                          value={formData.Brand} onChange={handleChange}
                          disabled={optionsLoading} sx={fieldSx}
                        >
                          {optionsLoading
                            ? <MenuItem disabled value="">Loading…</MenuItem>
                            : (formOptions.brands || FALLBACK_OPTIONS.brands).map(b => (
                              <MenuItem key={b} value={b}>{b}</MenuItem>
                            ))}
                          <MenuItem value="Other">Other</MenuItem>
                        </TextField>
                      </Grid>

                      {/* Model */}
                      <Grid item xs={12} sm={6}>
                        <TextField
                          select fullWidth label="Model" name="Model"
                          value={formData.Model} onChange={handleChange}
                          disabled={optionsLoading || !formData.Brand || formData.Brand === 'Other'} sx={fieldSx}
                        >
                          <MenuItem value=""><em>None / Unknown</em></MenuItem>
                          {(!optionsLoading && formData.Brand && formOptions.models && formOptions.models[formData.Brand]
                            ? formOptions.models[formData.Brand]
                            : []
                          ).map(m => (
                            <MenuItem key={m} value={m}>{m}</MenuItem>
                          ))}
                          <MenuItem value="Other">Other</MenuItem>
                        </TextField>
                      </Grid>

                      {/* Year */}
                      <Grid item xs={12} sm={6}>
                        <TextField
                          fullWidth label="Year" name="Year" type="number"
                          value={formData.Year} onChange={handleChange}
                          error={!!fieldErrors.Year} helperText={fieldErrors.Year}
                          inputProps={{ min: 1985, max: 2026 }} sx={fieldSx}
                        />
                      </Grid>

                      {/* Engine CC */}
                      <Grid item xs={12} sm={6}>
                        <TextField
                          fullWidth label="Engine CC" name="EngineCC" type="number"
                          value={formData.EngineCC} onChange={handleChange}
                          error={!!fieldErrors.EngineCC} helperText={fieldErrors.EngineCC}
                          inputProps={{ min: 50, max: 2000 }} sx={fieldSx}
                        />
                      </Grid>

                      {/* Mileage */}
                      <Grid item xs={12}>
                        <TextField
                          fullWidth label="Mileage (km)" name="Mileage" type="number"
                          value={formData.Mileage} onChange={handleChange}
                          error={!!fieldErrors.Mileage} helperText={fieldErrors.Mileage}
                          inputProps={{ min: 0, max: 500000 }} sx={fieldSx}
                        />
                      </Grid>

                      {/* Condition */}
                      <Grid item xs={12}>
                        <TextField
                          select fullWidth label="Condition" name="Condition"
                          value={formData.Condition} onChange={handleChange} sx={fieldSx}
                        >
                          {(formOptions.conditions || FALLBACK_OPTIONS.conditions).map(c => (
                            <MenuItem key={c} value={c}>{c}</MenuItem>
                          ))}
                        </TextField>
                      </Grid>

                      {/* Submit */}
                      <Grid item xs={12} sx={{ mt: 1 }}>
                        <Button
                          fullWidth variant="contained" size="large" type="submit"
                          disabled={loading}
                          sx={{
                            py: 1.8, fontSize: '1.05rem', fontWeight: 700,
                            letterSpacing: 0.5, borderRadius: 2,
                            bgcolor: ACCENT, textTransform: 'none',
                            boxShadow: `0 4px 14px 0 rgba(230,57,70,0.3)`,
                            '&:hover': {
                              bgcolor: ACCENT_DARK,
                              boxShadow: `0 6px 20px rgba(230,57,70,0.4)`,
                            },
                          }}
                        >
                          {loading ? <CircularProgress size={28} color="inherit" /> : 'Calculate AI Valuation'}
                        </Button>
                      </Grid>

                      {error && (
                        <Grid item xs={12}>
                          <Typography color="error" variant="body2" sx={{ textAlign: 'center', fontWeight: 500 }}>
                            {error}
                          </Typography>
                        </Grid>
                      )}
                    </Grid>
                  </form>
                </CardContent>
              </Card>
            </Fade>
          </Grid>

          {/* ── Results Column ──────────────────────────────────────────── */}
          <Grid item xs={12} md={7}>
            {result ? (
              <Box sx={{ display: 'flex', flexDirection: 'column', gap: 4 }}>

                {/* Predicted Price Card */}
                <Fade in timeout={800}>
                  <Card
                    elevation={0}
                    sx={{
                      borderRadius: 3, bgcolor: 'white',
                      border: '1px solid #e2e8f0',
                      borderLeft: `6px solid ${ACCENT}`,
                      boxShadow: '0 10px 15px -3px rgba(0,0,0,0.05)',
                      transition: 'transform 0.3s ease, box-shadow 0.3s ease',
                      '&:hover': { transform: 'translateY(-4px)', boxShadow: '0 20px 25px -5px rgba(0,0,0,0.1)' },
                    }}
                  >
                    <CardContent sx={{ p: 4, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <Box sx={{ width: '100%', overflow: 'hidden' }}>
                        <Typography variant="overline" sx={{ color: '#64748b', letterSpacing: 1.5, fontWeight: 700, fontSize: '0.85rem' }}>
                          AI Predicted Market Value
                        </Typography>
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 0.5, mb: 1, flexWrap: 'wrap' }}>
                          <Chip
                            label={result.segment === 'commuter' ? '≤150cc Commuter' : '>150cc Premium'}
                            size="small"
                            sx={{ bgcolor: 'rgba(230,57,70,0.08)', color: ACCENT_DARK, fontWeight: 700, border: `1px solid rgba(230,57,70,0.2)` }}
                          />
                          {!result.location_known && (
                            <Chip
                              label="⚠ Location not in training data"
                              size="small"
                              sx={{ bgcolor: '#fef9c3', color: '#92400e', fontWeight: 600 }}
                            />
                          )}
                        </Box>
                        <Typography
                          fontWeight="800"
                          sx={{
                            color: '#0f172a', mt: 1,
                            display: 'flex', alignItems: 'baseline', gap: { xs: 0.5, sm: 1 },
                            fontSize: { xs: '2.25rem', sm: '3rem', md: '3.75rem' },
                            flexWrap: 'wrap', lineHeight: 1.2,
                          }}
                        >
                          <span style={{ fontSize: '1.25rem', color: ACCENT, fontWeight: 600 }}>LKR</span>
                          <span style={{ wordBreak: 'break-word' }}>{fmtShort(result.predicted_price)}</span>
                        </Typography>
                      </Box>
                      <Box sx={{ p: 2, borderRadius: '50%', bgcolor: `rgba(230,57,70,0.06)`, display: { xs: 'none', sm: 'flex' } }}>
                        <TrendingUp size={40} color={ACCENT} />
                      </Box>
                    </CardContent>
                  </Card>
                </Fade>

                {/* SHAP Explanation Card */}
                <Fade in timeout={1000}>
                  <Card
                    elevation={0}
                    sx={{
                      borderRadius: 3, bgcolor: 'white',
                      border: '1px solid #e2e8f0',
                      boxShadow: '0 10px 15px -3px rgba(0,0,0,0.05)',
                      transition: 'transform 0.3s ease',
                      '&:hover': { transform: 'translateY(-4px)', boxShadow: '0 20px 25px -5px rgba(0,0,0,0.1)' },
                    }}
                  >
                    <Box sx={{ bgcolor: '#f1f5f9', py: 2.5, px: 4, borderBottom: '1px solid #e2e8f0' }}>
                      <Typography variant="h6" fontWeight="700" sx={{ color: '#1e293b', display: 'flex', alignItems: 'center', gap: 1 }}>
                        <Info size={20} color="#0f172a" />
                        Model Explainability (XAI — SHAP)
                      </Typography>
                    </Box>
                    <CardContent sx={{ p: 4 }}>
                      <Typography variant="body1" sx={{ color: '#475569', mb: 4, lineHeight: 1.7 }}>
                        The <strong>SHAP Waterfall Plot</strong> below shows the exact decision pathway of the XGBoost model.
                        It establishes the <strong>average market baseline</strong> (E[f(x)]) and applies positive/negative
                        contributions from each feature to arrive at the final predicted price (f(x)).
                      </Typography>

                      {/* SHAP image */}
                      <Box sx={{ p: 2, border: '1px solid #e2e8f0', borderRadius: 2, bgcolor: 'white', mb: 4 }}>
                        {shapImgError ? (
                          <Box sx={{ textAlign: 'center', py: 4 }}>
                            <Typography variant="body2" sx={{ color: '#dc2626', fontWeight: 600 }}>
                              ⚠️ SHAP plot could not be rendered. Feature impact cards below still show top drivers.
                            </Typography>
                          </Box>
                        ) : result.shap_image_base64 ? (
                          <Box
                            component="img"
                            src={`data:image/png;base64,${result.shap_image_base64}`}
                            alt="SHAP Waterfall Explanation"
                            onError={() => setShapImgError(true)}
                            sx={{ width: '100%', height: 'auto', display: 'block' }}
                          />
                        ) : (
                          <Box sx={{ textAlign: 'center', py: 4, color: '#94a3b8' }}>
                            <Typography variant="body2">SHAP plot not available from backend.</Typography>
                          </Box>
                        )}
                      </Box>

                      {/* Feature impact cards */}
                      <Typography variant="h5" fontWeight="800" sx={{ color: '#1e293b', mb: 1 }}>
                        Primary Price Drivers
                      </Typography>
                      <Typography variant="body2" sx={{ color: '#94a3b8', mb: 3, fontSize: '0.8rem' }}>
                        Each card shows the SHAP adjustment (+ or −) applied to the baseline average market price. <br/><br/>
                        <strong>Understanding the Values:</strong><br/>
                        • <strong>Positive (+) LKR</strong> means this feature makes your bike <em>more expensive</em> than the market average.<br/>
                        • <strong>Negative (−) LKR</strong> means this feature makes your bike <em>cheaper</em> than the market average.<br/>
                        • <strong>Age / Mileage:</strong> If your Age or Mileage card shows a <strong>Positive (+)</strong> number, it means your bike is <em>newer</em> or has <em>lower mileage</em> than the average used bike, earning you a premium! A Negative (−) number means it is older or heavily ridden, losing value.
                      </Typography>
                      <Grid container spacing={3}>
                        {result.top_features.map((feat, idx) => {
                          const pos = feat.impact > 0;
                          const name = feat.feature
                            .replace('Brand_', '')
                            .replace('Condition_', '')
                            .replace('Location_', '');
                          return (
                            <Grid item xs={12} sm={6} key={idx}>
                              <Card
                                elevation={0}
                                sx={{
                                  p: { xs: 2.5, md: 3 },
                                  border: '1px solid',
                                  borderColor: pos ? '#bbf7d0' : '#fecaca',
                                  bgcolor: pos ? '#f0fdf4' : '#fef2f2',
                                  borderRadius: 4, height: '100%',
                                  display: 'flex', flexDirection: 'column', justifyContent: 'center',
                                  transition: 'transform 0.2s ease, box-shadow 0.2s ease',
                                  '&:hover': {
                                    transform: 'translateY(-3px)',
                                    boxShadow: pos
                                      ? '0 10px 15px -3px rgba(22,163,74,0.1)'
                                      : '0 10px 15px -3px rgba(220,38,38,0.1)',
                                  },
                                }}
                              >
                                <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 2 }}>
                                  <Typography variant="overline" fontWeight="800"
                                    sx={{ color: pos ? '#166534' : '#991b1b', letterSpacing: 1.2, lineHeight: 1.2, mt: 0.5, pr: 2 }}>
                                    {name}
                                  </Typography>
                                  <Box sx={{ p: 1, borderRadius: '50%', bgcolor: pos ? '#dcfce7' : '#fee2e2', display: 'flex', color: pos ? '#16a34a' : '#dc2626' }}>
                                    {pos ? <TrendingUp size={20} strokeWidth={2.5} /> : <TrendingDown size={20} strokeWidth={2.5} />}
                                  </Box>
                                </Box>
                                <Typography variant="h4" fontWeight="900"
                                  sx={{
                                    color: pos ? '#15803d' : '#b91c1c',
                                    fontSize: { xs: '1.5rem', sm: '1.75rem', md: '2rem' },
                                    wordBreak: 'break-word',
                                    display: 'flex', alignItems: 'baseline', gap: 0.5,
                                  }}>
                                  <span style={{ fontSize: '1rem', fontWeight: 700, opacity: 0.8 }}>LKR</span>
                                  {pos ? '+' : ''}{fmtShort(feat.impact)}
                                </Typography>
                              </Card>
                            </Grid>
                          );
                        })}
                      </Grid>
                    </CardContent>
                  </Card>
                </Fade>
              </Box>
            ) : (
              /* Empty state */
              <Fade in timeout={800}>
                <Card
                  elevation={0}
                  sx={{
                    height: '100%', minHeight: '560px',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    bgcolor: 'white', border: '1px dashed #cbd5e1', borderRadius: 3,
                    transition: 'background-color 0.3s ease, border-color 0.3s ease',
                    '&:hover': { bgcolor: '#f8fafc', borderColor: '#94a3b8' },
                  }}
                >
                  <CardContent sx={{ textAlign: 'center', maxWidth: '350px' }}>
                    <Box sx={{
                      width: 72, height: 72, borderRadius: '50%', bgcolor: '#f1f5f9',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      margin: '0 auto 24px auto', color: '#64748b',
                    }}>
                      <Bike size={32} />
                    </Box>
                    <Typography variant="h6" fontWeight="700" sx={{ color: '#0f172a', mb: 1.5 }}>
                      Awaiting Bike Details
                    </Typography>
                    <Typography variant="body2" sx={{ color: '#64748b', lineHeight: 1.7 }}>
                      Fill in the bike specifications on the left and hit{' '}
                      <strong>Calculate AI Valuation</strong> to receive a price prediction
                      with a full SHAP transparency breakdown.
                    </Typography>
                  </CardContent>
                </Card>
              </Fade>
            )}
          </Grid>
        </Grid>

        {/* ── Market Insights Chart ─────────────────────────────────────── */}
        <Box sx={{ mt: 6 }}>
          <Fade in timeout={900}>
            <Card elevation={0} sx={{ border: '1px solid #e2e8f0', borderRadius: 4, bgcolor: 'white', overflow: 'hidden' }}>
              <CardContent sx={{ p: { xs: 3, md: 4 } }}>
                <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1, flexWrap: 'wrap', gap: 2 }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
                    <Box sx={{ p: 1.2, borderRadius: 2, bgcolor: 'rgba(230,57,70,0.08)', color: ACCENT, display: 'flex' }}>
                      <BarChart2 size={22} strokeWidth={2} />
                    </Box>
                    <Box>
                      <Typography variant="h6" fontWeight="800" sx={{ color: '#0f172a', lineHeight: 1.2 }}>
                        Market Price Comparison
                      </Typography>
                      <Typography variant="caption" sx={{ color: '#64748b' }}>
                        Median used bike prices by city
                        {formData.Brand ? ` · ${formData.Brand}` : ''}
                        {formData.Model ? ` ${formData.Model}` : ''}
                        {formData.Year ? ` · ${formData.Year}` : ''}
                        {formData.EngineCC ? ` · ${Number(formData.EngineCC)}cc` : ''}
                        {formData.Mileage ? ` · ${Number(formData.Mileage).toLocaleString()} km` : ''}
                      </Typography>
                    </Box>
                  </Box>
                  <Chip
                    label="Used Market"
                    size="small"
                    sx={{ bgcolor: 'rgba(230,57,70,0.08)', color: ACCENT_DARK, fontWeight: 700, border: `1px solid rgba(230,57,70,0.2)` }}
                  />
                </Box>

                {result && (
                  <Box sx={{ mb: 2, p: 2, bgcolor: '#fef9f0', borderRadius: 2, border: '1px solid #fde68a', display: 'flex', alignItems: 'center', gap: 1.5 }}>
                    <Box sx={{ width: 24, height: 3, bgcolor: '#dc2626', borderRadius: 1, flexShrink: 0, borderTop: '2px dashed #dc2626' }} />
                    <Typography variant="body2" sx={{ color: '#92400e', fontWeight: 600 }}>
                      Red dashed line = Your AI Predicted Price: <strong>{fmt(result.predicted_price)}</strong>
                    </Typography>
                  </Box>
                )}

                {marketLoading ? (
                  <Box sx={{ display: 'flex', justifyContent: 'center', py: 8 }}>
                    <CircularProgress size={36} sx={{ color: ACCENT }} />
                  </Box>
                ) : marketData && marketData.locations.length > 0 ? (
                  <Box sx={{ height: { xs: 320, md: 420 }, position: 'relative' }}>
                    <Chart
                      type="bar"
                      data={{
                        labels: marketData.locations,
                        datasets: [
                          {
                            type: 'bar' as const,
                            label: 'Median Price (LKR)',
                            data: marketData.median_prices,
                            backgroundColor: marketData.locations.map((loc) => {
                              const sel = marketData.selected_city
                                ? loc.toLowerCase() === marketData.selected_city.toLowerCase()
                                : false;
                              return sel ? `rgba(230,57,70,0.85)` : `rgba(230,57,70,0.25)`;
                            }),
                            borderColor: marketData.locations.map((loc) => {
                              const sel = marketData.selected_city
                                ? loc.toLowerCase() === marketData.selected_city.toLowerCase()
                                : false;
                              return sel ? ACCENT_DARK : ACCENT;
                            }),
                            borderWidth: marketData.locations.map((loc) => {
                              const sel = marketData.selected_city
                                ? loc.toLowerCase() === marketData.selected_city.toLowerCase()
                                : false;
                              return sel ? 2.5 : 1;
                            }),
                            borderRadius: 6,
                          },
                          ...(result ? [{
                            type: 'line' as const,
                            label: 'Your Predicted Price',
                            data: marketData.locations.map(() => result.predicted_price),
                            borderColor: '#dc2626',
                            borderWidth: 2,
                            borderDash: [8, 4],
                            pointRadius: 0,
                            fill: false,
                            tension: 0,
                          }] : []),
                        ],
                      }}
                      options={{
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {
                          legend: {
                            display: !!result,
                            labels: {
                              filter: (item: any) => item.text === 'Your Predicted Price',
                              color: '#dc2626',
                              font: { size: 12, weight: 'bold' },
                            },
                          },
                          tooltip: {
                            callbacks: {
                              label: (ctx: TooltipItem<'bar' | 'line'>) => {
                                if (ctx.dataset.type === 'line') {
                                  return `AI Predicted: LKR ${Number(ctx.parsed.y).toLocaleString('en-LK')}`;
                                }
                                const count = marketData?.counts[ctx.dataIndex];
                                return [
                                  `Median: LKR ${Number(ctx.parsed.y).toLocaleString('en-LK')}`,
                                  `Listings: ${count ?? '—'}`,
                                ];
                              },
                            },
                          },
                        },
                        scales: {
                          x: {
                            grid: { display: false },
                            ticks: { font: { size: 11, weight: 600 }, color: '#475569', maxRotation: 45 },
                          },
                          y: {
                            grid: { color: '#f1f5f9' },
                            ticks: {
                              callback: (v: number | string) => `${(Number(v) / 1_000_000).toFixed(1)}M`,
                              font: { size: 11 }, color: '#64748b',
                            },
                          },
                        },
                      }}
                    />
                  </Box>
                ) : (
                  <Box sx={{ textAlign: 'center', py: 6, color: '#94a3b8' }}>
                    <BarChart2 size={40} strokeWidth={1.5} />
                    <Typography variant="body2" sx={{ mt: 1 }}>
                      {marketError || 'No market data available'}
                    </Typography>
                    {marketError && (
                      <Typography variant="caption" sx={{ color: '#dc2626', mt: 1, display: 'block' }}>
                        Tip: Make sure the backend is running: <code>uvicorn app:app --reload --port 8000</code>
                      </Typography>
                    )}
                  </Box>
                )}
              </CardContent>
            </Card>
          </Fade>
        </Box>

      </Container>
    </Box>
  );
};

export default BikeValuationPage;
